import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import prepare_renoace_firmware as firmware


class FirmwareStageTests(unittest.TestCase):
    def setUp(self):
        private = ROOT / "out/community-pclm10"
        self.temporary = tempfile.TemporaryDirectory(dir=private)
        self.root = Path(self.temporary.name).resolve()
        self.assertTrue(self.root.is_relative_to(private.resolve()))
        self.addCleanup(self.temporary.cleanup)
        self.source = self.root / "source"
        self.source.mkdir()
        self.files = {}
        names = set(firmware.firmware_paths()) - {
            firmware.SEGMENT + ".part" + str(i) for i in range(3)}
        for name in sorted(names | {firmware.SEGMENT}):
            data = (bytes(range(75)) if name == firmware.SEGMENT else
                    b"firmware" * 75 if name.endswith("modem.b19") else name.encode())
            path = self.source / name.removeprefix("/private/")
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            self.files[name.removeprefix("/")] = {
                "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        self.manifest()

    def manifest(self):
        (self.source / "package-with-bt.json").write_text(json.dumps({"files": self.files}))

    @unittest.skipUnless(shutil.which("cc"), "requires native installer compiler")
    def test_kernel_creates_firmware_directories_without_gpu_files_and_keeps_commit_guards(self):
        text = (ROOT / "device/renoace/kernel-builder/pclm10_bootfiles.c").read_text()
        table = text[text.index("static const struct"):text.index("static int\npclm10_file_digest")]
        commit = text[text.index("static int\npclm10_commit_bootfiles"):
                      text.index("int pclm10_install_bootfiles(void);")]
        fixture = r'''
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#define VDIR 2
#define NULLVP NULL
#define FREAD 1
#define UIO_SYSSPACE 0
#define AT_FDCWD -100
#define CAST_USER_ADDR_T(x) ((uintptr_t)(x))
typedef const char *vnode_t;
struct vnode_attr {int va_type,va_mode,va_uid,va_gid;};
#define VATTR_INIT(v) memset(v,0,sizeof(*(v)))
#define VATTR_SET(v,k,x) ((v)->k=(x))
#define VATTR_WANTED(v,k) ((void)(v))
static unsigned writes, firmware_dirs, exists;
static int bad_directory;
static void *vfs_context_kernel(void) {return NULL;}
static int pclm10_file_digest(const char *path,unsigned char out[32]) {
    unsigned bit=strstr(path,"rmtfs/")?2:1;
    if(!(exists&bit))return ENOENT;
    memset(out,0x5a,32);return 0;
}
static int pclm10_bootfile_write(const char *path,const unsigned char *data,unsigned size,int mode) {
    assert(size==4 && !memcmp(data,"test",4));
    assert(!strncmp(path,"/private/var/local/fw/",22));
    if(strstr(path,"rmtfs/")){assert(mode==0600);exists|=2;}
    else {assert(mode==0644);exists|=1;}
    writes++;return 0;
}
static int mkdir1at(void *ctx,uintptr_t name,struct vnode_attr *va,int fd,int space) {
    (void)ctx;(void)fd;(void)space;const char *path=(const char *)name;
    assert(!strstr(path,"SweetMetal2"));
    assert(va->va_type==VDIR && !va->va_uid && !va->va_gid);
    if(strstr(path,"/fw"))firmware_dirs++;
    assert(va->va_mode==(strstr(path,"rmtfs")?0700:0755));return EEXIST;
}
static int vnode_open(const char *path,int flags,int mode,int options,vnode_t *vp,void *ctx) {
    (void)mode;(void)options;(void)ctx;
    assert((flags&(O_DIRECTORY|O_NOFOLLOW))==(O_DIRECTORY|O_NOFOLLOW));*vp=path;return 0;
}
static int vnode_getattr(vnode_t vp,struct vnode_attr *va,void *ctx) {
    (void)ctx;va->va_uid=0;va->va_mode=bad_directory && strstr(vp,"/fw")?0777:0755;return 0;
}
static int vnode_vtype(vnode_t vp) {(void)vp;return VDIR;}
static int vnode_close(vnode_t vp,int flags,void *ctx) {(void)vp;(void)flags;(void)ctx;return 0;}
static int sync_internal(void) {return 0;}
''' + table + commit + r'''
int main(void) {
    unsigned n=sizeof(pclm10_bootfiles)/sizeof(pclm10_bootfiles[0]);
    const unsigned char *files[sizeof(pclm10_bootfiles)/sizeof(pclm10_bootfiles[0])]={0};
    unsigned sizes[sizeof(pclm10_bootfiles)/sizeof(pclm10_bootfiles[0])]={0};
    unsigned char data[68]={0};memset(data+32,0x5a,32);memcpy(data+64,"test",4);
    for(unsigned i=0;i<n;i++)if(!strcmp(pclm10_bootfiles[i].property,"bootfile,fw-crbtfw21.tlv") ||
        !strcmp(pclm10_bootfiles[i].property,"bootfile,fw-modemst1.img")){files[i]=data;sizes[i]=4;}
    assert(!pclm10_commit_bootfiles(files,sizes,n,2) && writes==2 && firmware_dirs==4);
    assert(!pclm10_commit_bootfiles(files,sizes,n,2) && writes==2);
    bad_directory=1;
    assert(pclm10_commit_bootfiles(files,sizes,n,2)==EPERM && writes==2);
    bad_directory=0;files[n-1]=data;sizes[n-1]=4;
    assert(pclm10_commit_bootfiles(files,sizes,n,3)==EINVAL && writes==2);
}
'''
        source, executable = self.root / "commit.c", self.root / "commit"
        source.write_text(fixture)
        subprocess.run(["cc", "-D_GNU_SOURCE", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", str(source), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    def test_stages_roundtrip_all_files_with_bounded_payloads_and_private_nv_modes(self):
        output = self.root / "stages"
        with mock.patch.multiple(firmware, PART_BYTES=32, MAX_PAYLOAD=1024, MAX_EXPANDED=2048):
            report = firmware.prepare(self.source, output)
        self.assertGreater(len(report["stages"]), 1)
        decoded = {}
        for batch in report["stages"]:
            self.assertLessEqual(batch["encoded_bytes"], 1024)
            self.assertLessEqual(batch["expanded_bytes"], 2048)
            self.assertEqual(batch["encoded_bytes"], sum(v["encoded_bytes"] for v in batch["files"].values()))
            for prop, entry in batch["files"].items():
                blob = (output / batch["directory"] / entry["filename"]).read_bytes()
                self.assertEqual(blob[:32], bytes(32))
                self.assertEqual(hashlib.sha256(blob).hexdigest(), entry["encoded_sha256"])
                raw = blob[64:]
                if raw[:8] == b"PCLMZ001":
                    size = struct.unpack_from("<I", raw, 8)[0]
                    raw = zlib.decompress(raw[12:])
                    self.assertEqual(len(raw), size)
                self.assertEqual(hashlib.sha256(raw).digest(), blob[32:64])
                self.assertEqual(len(raw), entry["bytes"])
                self.assertEqual(firmware.firmware_paths()[entry["destination"]][0], prop)
                self.assertEqual(entry["mode"], 0o600 if "/rmtfs/" in entry["destination"] else 0o644)
                self.assertNotIn(entry["destination"], decoded)
                decoded[entry["destination"]] = raw
        self.assertEqual(set(decoded), set(firmware.firmware_paths()))
        self.assertEqual(b"".join(decoded[firmware.SEGMENT + ".part" + str(i)] for i in range(3)),
                         bytes(range(75)))
        self.assertFalse(report["installed"])
        self.assertFalse(report["radio_autostart"])

    def test_rejects_incomplete_tampered_and_unrecognized_sources_without_output(self):
        name = next(iter(self.files))
        expected = self.files.pop(name)
        self.manifest()
        with mock.patch.object(firmware, "PART_BYTES", 32):
            with self.assertRaisesRegex(ValueError, "incomplete"):
                firmware.prepare(self.source, self.root / "missing")
        self.assertFalse((self.root / "missing").exists())
        self.files[name] = expected
        self.manifest()
        path = self.source / name.removeprefix("private/")
        original = path.read_bytes()
        path.write_bytes(b"changed")
        with mock.patch.object(firmware, "PART_BYTES", 32):
            with self.assertRaisesRegex(ValueError, "manifest"):
                firmware.prepare(self.source, self.root / "tampered")
        self.assertFalse((self.root / "tampered").exists())
        path.write_bytes(original)
        self.files["private/var/local/fw/../../bad"] = {"bytes": 1, "sha256": "0" * 64}
        self.manifest()
        with mock.patch.object(firmware, "PART_BYTES", 32):
            with self.assertRaisesRegex(ValueError, "unrecognized"):
                firmware.prepare(self.source, self.root / "escaped")
        self.assertFalse((self.root / "escaped").exists())


if __name__ == "__main__":
    unittest.main()
