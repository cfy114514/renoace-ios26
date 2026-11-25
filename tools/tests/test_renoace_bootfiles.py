import hashlib
import importlib.util
import json
from pathlib import Path
import plistlib
import re
import shutil
import struct
import subprocess
import tempfile
import unittest
import zlib


ROOT = Path(__file__).resolve().parents[2]
XNU_ZLIB = ROOT / "out/community-pclm10/xnu-gpu/libkern/zlib"
spec = importlib.util.spec_from_file_location("bootfiles", ROOT / "tools/prepare_renoace_bootfiles.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class BootfileTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_private_wifi_config_does_not_break_radio_gpu_or_firmware_groups(self):
        text = (ROOT / "device/renoace/kernel-builder/pclm10_bootfiles.c").read_text()
        properties = re.findall(r'\{"(bootfile,[^"]+)",', text[:text.index("static int\npclm10_file_digest")])
        guard = text[text.index("\tif (files[nfiles - 1]"):
                     text.index("\t/* Check all current files")]
        firmware = text[text.index("\tint firmware = 0;"):
                        text.index("\tconst struct { const char *path; int mode, needed; } directories")]
        slots = {name: properties.index("bootfile," + name) for name in
                 ("cache-original", "btctl", "wland", "btprobe", "metal", "turnip",
                  "metal-info", "metal-seal", "m2vtest", "m2vprobe", "wlan-conf",
                  "fw-modem.mdt", "launchd-cache", "wifi-policy125", "bluetool-bootstrap90")}
        defines = "".join(f"#define {name.replace('-', '_').replace('.', '_')} {index}\n"
                          for name, index in slots.items())
        source = "#include <assert.h>\n#include <errno.h>\n" + defines
        source += f"#define COUNT {len(properties)}\n"
        source += "static int validate(const unsigned char *files[COUNT], int *out) {\nunsigned nfiles=COUNT;\n"
        source += guard + firmware + "*out=firmware;return 0;\n}\n"
        source += r'''
int main(void) {
    const unsigned char byte=1, *files[COUNT]={0}; int firmware;
    files[wlan_conf]=&byte;
    assert(!validate(files,&firmware) && !firmware);
    files[wifi_policy125]=&byte; assert(validate(files,&firmware)==EINVAL); files[wifi_policy125]=0;
    files[bluetool_bootstrap90]=&byte; assert(validate(files,&firmware)==EINVAL); files[bluetool_bootstrap90]=0;
    files[cache_original]=files[btctl]=files[wland]=files[btprobe]=files[launchd_cache]=&byte;
    assert(!validate(files,&firmware) && !firmware);
    files[wifi_policy125]=files[bluetool_bootstrap90]=&byte;
    assert(!validate(files,&firmware) && !firmware);
    files[metal]=files[turnip]=files[metal_info]=files[metal_seal]=&byte;
    assert(!validate(files,&firmware) && !firmware);
    files[turnip]=0; assert(validate(files,&firmware)==EINVAL);
    files[turnip]=&byte; files[m2vprobe]=&byte;
    assert(validate(files,&firmware)==EINVAL);
    files[m2vtest]=&byte; assert(!validate(files,&firmware) && !firmware);
    files[fw_modem_mdt]=&byte; assert(!validate(files,&firmware) && firmware);
    files[btprobe]=0; assert(validate(files,&firmware)==EINVAL);
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "groups.c").write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "groups.c"),
                            "-o", str(path / "groups")], check=True)
            subprocess.run([str(path / "groups")], check=True)

    def test_native_wifi_adds_launchd_gate_without_changing_existing_nodes(self):
        tree, chosen, arm_io = (builder.adt.Node() for _ in range(3))
        tree.props = [("name", 0, b"device-tree\0"), ("AAPL,phandle", 0, struct.pack("<I", 20))]
        chosen.props = [("name", 0, b"chosen\0"), ("mac-address-wifi0", 0, b"\x02abcde")]
        arm_io.props = [("name", 0, b"arm-io\0")]
        tree.children = [chosen, arm_io]
        original_chosen = builder.adt.serialize(chosen)
        enabled = builder.enable_native_wifi(builder.adt.serialize(tree))
        self.assertEqual(builder.enable_native_wifi(enabled), enabled)
        parsed, _ = builder.adt.parse(enabled)
        self.assertEqual(builder.adt.serialize(parsed.children[0]), original_chosen)
        wlan, = parsed.children[1].children
        self.assertEqual(wlan.name, "wlan")
        self.assertEqual(wlan.prop("compatible"), b"flame,wcn3990\0")
        self.assertEqual(struct.unpack("<I", wlan.prop("AAPL,phandle")), (21,))
        wlan.props.append(("device_type", 0, b"wrong\0"))
        wlan.props = [p for p in wlan.props if p[0] != "compatible"]
        with self.assertRaisesRegex(ValueError, "conflicting"):
            builder.enable_native_wifi(builder.adt.serialize(parsed))
        with self.assertRaisesRegex(ValueError, "trailing"):
            builder.enable_native_wifi(enabled + b"extra")

    def test_panic_buffer_uses_own_reserved_ramoops_and_rejects_unknown_regions(self):
        for address in (0x17e000000, 0x27ff00000, 0xb7e00000):
            tree, chosen, pram = (builder.adt.Node() for _ in range(3))
            tree.props = [("name", 0, b"device-tree\0")]
            chosen.props = [("name", 0, b"chosen\0")]
            pram.props = [("name", 0, b"pram\0"), ("reg", 0, struct.pack("<QQ", address, 0x100000))]
            tree.children = [chosen, pram]
            result = builder.embed(builder.adt.serialize(tree), {})
            parsed, _ = builder.adt.parse(result)
            actual, = [node for node in parsed.children if node.name == "pram"]
            self.assertEqual(struct.unpack("<QQ", actual.prop("reg")), (0xb7e00000, 0x100000))
            self.assertEqual(builder.embed(result, {}), result)
        for invalid in (b"bad", struct.pack("<QQ", 0x80000000, 0x100000)):
            pram.props = [("name", 0, b"pram\0"), ("reg", 0, invalid)]
            with self.assertRaisesRegex(ValueError, "panic buffer"):
                builder.embed(builder.adt.serialize(tree), {})

    def test_boot_arguments_fit_the_ios16_kernel_buffer(self):
        for valid in ("", "a" * 607, "\u00e9" * 303):
            builder.validate_bootargs(valid)
        for invalid in ("a" * 608, "\u00e9" * 304, "sweetmtl=2\0pclm10-install=1"):
            with self.assertRaisesRegex(ValueError, "607 bytes"):
                builder.validate_bootargs(invalid)

    @unittest.skipUnless(shutil.which("cc") and (XNU_ZLIB / "inflate.c").is_file(),
                         "requires host C compiler and prepared XNU zlib")
    def test_kernel_expansion_checks_bounds_corruption_and_releases_memory(self):
        text = (ROOT / "device/renoace/kernel-builder/pclm10_bootfiles.c").read_text()
        start = text.index("static void *\npclm10_zalloc")
        end = text.index("static int\npclm10_commit_bootfiles", start)
        data = b"driver-byte" * 1000
        blob = bytes(64) + b"PCLMZ001" + struct.pack("<I", len(data)) + zlib.compress(data)
        source = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <zlib.h>
#define Z_WAITOK 0
#define Z_ZERO 1
static unsigned live, calls, fail_at;
static void *kalloc_data(unsigned size, unsigned flags) {
    (void)flags;
    if (++calls == fail_at) return NULL;
    ++live; return calloc(1, size);
}
static void kfree_data(void *data, unsigned size) {
    assert(size && live); --live; free(data);
}
''' + text[start:end] + "\nstatic unsigned char blob[] = {" + ",".join(map(str, blob)) + r'''};
int main(void) {
    const unsigned char *file; unsigned size; unsigned char *allocated;
    assert(!pclm10_zalloc(NULL, UINT32_MAX, UINT32_MAX));
    assert(!pclm10_zalloc(NULL, 0, 1) && !live);
    pclm10_zfree(NULL, NULL);
    assert(!pclm10_bootfile_expand(blob, sizeof(blob), 20000, &file, &size, &allocated));
    assert(size == 11000 && live == 1 && allocated == file);
    for (unsigned i = 0; i < size; ++i) assert(file[64+i] == (unsigned char)"driver-byte"[i%11]);
    kfree_data(allocated, size+64); assert(!live);
    assert(pclm10_bootfile_expand(blob, sizeof(blob), 11063, &file, &size, &allocated) == EINVAL && !live);
    blob[sizeof(blob)-1] ^= 1;
    assert(pclm10_bootfile_expand(blob, sizeof(blob), 20000, &file, &size, &allocated) == EINVAL && !live);
    blob[sizeof(blob)-1] ^= 1; blob[72] ^= 1;
    assert(pclm10_bootfile_expand(blob, sizeof(blob), 20000, &file, &size, &allocated) == EINVAL && !live);
    blob[72] ^= 1;
    assert(pclm10_bootfile_expand(blob, 64, 20000, &file, &size, &allocated) == EINVAL && !live);
    assert(pclm10_bootfile_expand(blob, sizeof(blob)-1, 20000, &file, &size, &allocated) == EINVAL && !live);
    unsigned char trailing[sizeof(blob)+1];
    memcpy(trailing, blob, sizeof(blob)); trailing[sizeof(blob)] = 0;
    assert(pclm10_bootfile_expand(trailing, sizeof(trailing), 20000, &file, &size, &allocated) == EINVAL && !live);
    fail_at = calls + 1;
    assert(pclm10_bootfile_expand(blob, sizeof(blob), 20000, &file, &size, &allocated) == ENOMEM && !live);
    fail_at = calls + 2;
    assert(pclm10_bootfile_expand(blob, sizeof(blob), 20000, &file, &size, &allocated) == ENOMEM && !live);
    fail_at = 0;
    unsigned char plain[80] = {0};
    assert(!pclm10_bootfile_expand(plain, sizeof(plain), 80, &file, &size, &allocated));
    assert(file == plain && size == 16 && !allocated && !live);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            include = path / "include"
            (include / "os").mkdir(parents=True)
            (include / "machine").mkdir()
            for name in ("zlib.h", "zconf.h"):
                shutil.copyfile(XNU_ZLIB.parent / "libkern" / name, include / name)
            (include / "os/base.h").write_text("#define OS_FALLTHROUGH __attribute__((fallthrough))\n")
            (include / "machine/limits.h").write_text("#include <limits.h>\n")
            (path / "expand.c").write_text(source)
            # XNU disables zlib's default allocators; the host libz cannot catch that contract.
            subprocess.run([
                "cc", "-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                "-Wno-implicit-fallthrough", "-Wno-sign-compare", "-DNO_ZCFUNCS",
                "-fsanitize=address,undefined", "-I" + str(include),
                "-I" + str(XNU_ZLIB), str(path / "expand.c"),
                *[str(XNU_ZLIB / (name + ".c")) for name in
                  ("adler32", "z_crc32", "inffast", "inftrees", "inflate", "zutil", "uncompr")],
                "-o", str(path / "expand")
            ], check=True)
            subprocess.run([str(path / "expand")], check=True)

    def test_gpu_phases_keep_fixed_paths_hashes_and_launchd_jobs(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = {"sdk_pin": "0222fd5413cf4b9af096f37b4621afa2688572f7", "artifacts": {}}
            for _, name, _ in builder.GPU:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(name.encode())
                manifest["artifacts"][name] = {"bytes": path.stat().st_size,
                    "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
            (root / "build.json").write_text(json.dumps(manifest))
            props, entries = {}, {}
            builder.add_gpu(props, entries, root)
            self.assertEqual(set(props), {row[0] for row in builder.GPU[:-1]})
            large = b"GPU code " * 10000
            name = builder.GPU[0][1]
            (root / name).write_bytes(large)
            manifest["artifacts"][name] = {"bytes": len(large), "sha256": hashlib.sha256(large).hexdigest()}
            (root / "build.json").write_text(json.dumps(manifest))
            builder.add_gpu(props, entries, root)
            packed = props["bootfile,metal"][64:]
            self.assertEqual(packed[:8], b"PCLMZ001")
            self.assertEqual(struct.unpack_from("<I", packed, 8)[0], len(large))
            self.assertEqual(zlib.decompress(packed[12:]), large)
            original = {"LaunchDaemons": {"existing": {"Label": "existing"}}}
            cache = plistlib.dumps(original)
            props = {"bootfile,launchd-cache": bytes(64) + cache}
            entries = {}
            builder.add_gpu(props, entries, root, probe=True)
            jobs = plistlib.loads(props["bootfile,launchd-cache"][64:])["LaunchDaemons"]
            self.assertEqual(jobs["existing"], original["LaunchDaemons"]["existing"])
            self.assertEqual(jobs[builder.PROBE_PATH], builder.PROBE)
            self.assertEqual(jobs[builder.PROBE_PATH]["JetsamMemoryLimit"], 2048)
            self.assertEqual(jobs[builder.PROBE_PATH]["JetsamProperties"]["JetsamMemoryLimit"], 2048)
            self.assertNotIn("bootfile,metal", props)
            bad = dict(builder.PROBE, ProgramArguments=["wrong"])
            cache = plistlib.dumps({"LaunchDaemons": {builder.PROBE_PATH: bad}})
            with self.assertRaisesRegex(ValueError, "conflicting GPU"):
                builder.add_gpu({"bootfile,launchd-cache": bytes(64) + cache}, {}, root, probe=True)
            (root / "m2vtest").write_bytes(b"tampered")
            with self.assertRaisesRegex(ValueError, "manifest"):
                builder.add_gpu({}, {}, root, probe=True)

    def test_manifests_fix_destinations_and_guard_the_live_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = {"launchd_original_sha256": hashlib.sha256(b"original cache").hexdigest(), "files": {}}
            for prop, name, destination in builder.RADIO:
                data = b"original cache" if name == "launchd.original.plist" else name.encode()
                (root / name).write_bytes(data)
                if name != "launchd.original.plist":
                    manifest["files"][name] = {"destination": destination, "bytes": len(data),
                                                "sha256": hashlib.sha256(data).hexdigest()}
            (root / "manifest.json").write_text(json.dumps(manifest))
            properties, entries = builder.radio_properties(root)
            self.assertEqual(len(entries), 5)
            self.assertEqual(properties["bootfile,btctl"][:32], bytes(32))
            self.assertEqual(properties["bootfile,launchd-cache"][:32],
                             hashlib.sha256(b"original cache").digest())
            updated = root / "updated"
            shutil.copytree(root, updated)
            data = b"updated executable"
            (updated / "btctl").write_bytes(data)
            manifest["files"]["btctl"].update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            (updated / "manifest.json").write_text(json.dumps(manifest))
            changes, _ = builder.radio_properties(updated, root)
            self.assertEqual(changes["bootfile,btctl"][:32], hashlib.sha256(b"btctl").digest())
            self.assertEqual(changes["bootfile,launchd-cache"][:32], hashlib.sha256(b"launchd.plist").digest())
            (updated / "launchd.original.plist").write_bytes(b"different original")
            manifest["launchd_original_sha256"] = hashlib.sha256(b"different original").hexdigest()
            (updated / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaises(ValueError):
                builder.radio_properties(updated, root)
            (root / "btctl").write_bytes(b"changed executable")
            with self.assertRaises(ValueError):
                builder.radio_properties(root)

    def test_embed_preserves_existing_properties_and_rejects_conflicts(self):
        tree, chosen = builder.adt.Node(), builder.adt.Node()
        tree.props = [("name", 0, b"device-tree\0")]
        chosen.props = [("name", 0, b"chosen\0"), ("mac-address-wifi0", 0, b"\x02abcde")]
        tree.children = [chosen]
        original = builder.adt.serialize(tree)
        props = {"bootfile,btctl": bytes(64) + b"program"}
        first = builder.embed(original, props)
        self.assertEqual(builder.embed(first, props), first)
        with self.assertRaises(ValueError):
            builder.embed(first, {"bootfile,btctl": b"conflict"})
        with self.assertRaises(ValueError):
            builder.embed(original + b"trailing", props)
        with self.assertRaisesRegex(ValueError, "16 MiB"):
            builder.embed(original, {"bootfile,metal": bytes(16 * 1024 * 1024)})

    def test_full_ios_vnode_budget_overrides_xsmall_without_lowering_existing_limits(self):
        for current in (None, 1024, 65536):
            tree, chosen, defaults = (builder.adt.Node() for _ in range(3))
            tree.props = [("name", 0, b"device-tree\0")]
            chosen.props = [("name", 0, b"chosen\0")]
            tree.children = [chosen]
            if current is not None:
                defaults.props = [("name", 0, b"defaults\0"), ("other", 0, b"preserved"),
                                  ("kern.maxvnodes", 0, struct.pack("<I", current))]
                tree.children.append(defaults)
            packed = builder.embed(builder.adt.serialize(tree), {})
            parsed, used = builder.adt.parse(packed)
            self.assertEqual(used, len(packed))
            actual, = [node for node in parsed.children if node.name == "defaults"]
            self.assertEqual(struct.unpack("<I", actual.prop("kern.maxvnodes"))[0],
                             max(current or 0, 16384))
            self.assertEqual(struct.unpack("<I", actual.prop("kern.max_task_pmem"))[0], 0)
            if current is not None:
                self.assertEqual(actual.prop("other"), b"preserved")
            self.assertEqual(builder.embed(packed, {}), packed)
        for invalid in (b"bad", struct.pack("<I", 0xffffffff)):
            defaults.props = [("name", 0, b"defaults\0"), ("kern.maxvnodes", 0, invalid)]
            with self.assertRaisesRegex(ValueError, "kern.maxvnodes"):
                builder.embed(builder.adt.serialize(tree), {})
        for current in (0, 64, 2048, 4096):
            defaults.props = [("name", 0, b"defaults\0"),
                              ("kern.max_task_pmem", 0, struct.pack("<I", current))]
            packed = builder.embed(builder.adt.serialize(tree), {})
            parsed, _ = builder.adt.parse(packed)
            actual, = [node for node in parsed.children if node.name == "defaults"]
            self.assertEqual(struct.unpack("<I", actual.prop("kern.max_task_pmem"))[0],
                             max(current, 2048) if current else 0)
        for invalid in (b"bad", struct.pack("<I", 0xffffffff)):
            defaults.props = [("name", 0, b"defaults\0"), ("kern.max_task_pmem", 0, invalid)]
            with self.assertRaisesRegex(ValueError, "kern.max_task_pmem"):
                builder.embed(builder.adt.serialize(tree), {})


if __name__ == "__main__":
    unittest.main()
