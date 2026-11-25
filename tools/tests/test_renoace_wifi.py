import importlib.util
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_wifi import prepare


@unittest.skipUnless((ROOT / "references/ios-flame/phone/wifi").is_dir(), "pinned flame source is not installed")
class RenoAceWifiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix="renoace-wifi-test-")
        self.addCleanup(self.directory.cleanup)
        self.output = Path(self.directory.name) / "wifi"
        prepare(ROOT / "references/ios-flame", self.output, "fixture-wifi")

    @unittest.skipUnless(shutil.which("cc"), "requires native firmware-reader compiler")
    def test_firmware_reader_combines_fixed_parts_and_rejects_partial_or_failed_reads(self):
        text = (self.output / "wland.c").read_text()
        start = text.index("/* Included in the prepared wland.c")
        reader = text[start:text.index("\nstruct phdr {", start)]
        source = r'''
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#define FW_DIR "."
static unsigned opened;
static int fail_alloc, fail_read, fail_tell, fail_seek;
static FILE *reader_open(const char *p, const char *m) {
    FILE *f = fopen(p,m); if(f){opened++;} return f;
}
static int reader_close(FILE *f) { assert(opened);opened--;return fclose(f); }
static void *reader_alloc(size_t count, size_t size) {return fail_alloc?NULL:calloc(count,size);}
static size_t reader_read(void *p,size_t a,size_t b,FILE *f) {
    size_t n=fread(p,a,b,f);return fail_read && n?n-1:n;
}
static long reader_tell(FILE *f) {return fail_tell?-1:ftell(f);}
static int reader_seek(FILE *f,long offset,int where) {return fail_seek?-1:fseek(f,offset,where);}
#define fopen reader_open
#define fclose reader_close
#define calloc reader_alloc
#define fread reader_read
#define ftell reader_tell
#define fseek reader_seek
''' + reader + r'''
#undef fopen
#undef fclose
#undef calloc
#undef fread
#undef ftell
#undef fseek
static void fixture(const char *path,size_t size,uint8_t value) {
    FILE *f=fopen(path,"wb");assert(f);
    uint8_t block[4096];memset(block,value,sizeof block);
    while(size){size_t n=size<sizeof block?size:sizeof block;assert(fwrite(block,1,n,f)==n);size-=n;}
    assert(!fclose(f));
}
static void rejected(const char *path) {
    size_t n=123;assert(!slurp(path,&n) && !n && !opened);
}
int main(void) {
    size_t n;uint8_t *p;
    fixture("regular.bin",5,0xa5);
    p=slurp("regular.bin",&n);assert(p && n==5 && !opened);
    for(unsigned i=0;i<5;i++)assert(p[i]==0xa5);
    for(unsigned i=0;i<3;i++){assert(!p[n+i]);}free(p);
    fail_alloc=1;rejected("regular.bin");fail_alloc=0;
    fail_read=1;rejected("regular.bin");fail_read=0;
    fail_tell=1;rejected("regular.bin");fail_tell=0;
    fail_seek=1;rejected("regular.bin");fail_seek=0;
    rejected("./modem.b24");rejected("./other.b24");
    fixture("modem.b24.part0",PCLM10_FW_PART_BYTES,0x11);
    fixture("modem.b24.part1",PCLM10_FW_PART_BYTES,0x22);
    fixture("modem.b24.part2",7,0x33);
    p=slurp("./modem.b24",&n);assert(p && n==2*PCLM10_FW_PART_BYTES+7 && !opened);
    for(size_t i=0;i<n;i++)assert(p[i]==(i<PCLM10_FW_PART_BYTES?0x11:i<2*PCLM10_FW_PART_BYTES?0x22:0x33));
    for(unsigned i=0;i<3;i++){assert(!p[n+i]);}free(p);
    assert(!unlink("modem.b24.part1"));rejected("./modem.b24");
    fixture("modem.b24.part1",PCLM10_FW_PART_BYTES-1,0x22);rejected("./modem.b24");
    fixture("modem.b24.part1",PCLM10_FW_PART_BYTES,0x22);
    fixture("modem.b24.part2",PCLM10_FW_PART_BYTES+1,0x33);rejected("./modem.b24");
    fixture("modem.b24",5,0x44);
    p=slurp("./modem.b24",&n);assert(p && n==5 && p[0]==0x44 && !opened);free(p);
    fixture("empty",0,0);rejected("empty");
}
'''
        path = self.output.parent / "firmware-test.c"
        path.write_text(source)
        executable = self.output.parent / "firmware-test"
        subprocess.run(["cc", "-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", str(path), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], cwd=self.output.parent, check=True)

    def test_same_identity_in_adt_and_wireless_protocols(self):
        sys.path.insert(0, str(ROOT / "references/ios-sweet/tools"))
        spec = importlib.util.spec_from_file_location(
            "pclm10_wifi_adt", ROOT / "references/community-pclm10/scripts/mkadt-sweet-pclm10.py")
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        tree = builder.build(d22ap_adt=None, identity_seed="fixture-wifi")
        chosen = next(node for node in tree.children if node.name == "chosen")
        radio = (self.output / "radio.c").read_text()
        self.assertNotIn("POOL_PA", radio)
        match = re.search(r"const uint8_t radio_mac\[6\] = \{([^}]+)\}", radio)
        address = bytes(int(byte.strip(), 0) for byte in match[1].split(","))
        self.assertEqual(address, chosen.prop("mac-address-wifi0"))
        wlfw = (self.output / "wlfw.c").read_text()
        self.assertIn("qmi_tlv(&q, 0x10, radio_mac, 6)", wlfw)
        self.assertNotIn("bdwlan-flame", wlfw)
        self.assertIn('{ "ldoc11", 3312 }', (self.output / "wland.c").read_text())
        wland = (self.output / "wland.c").read_text()
        self.assertLess(wland.index("pclm10_wifi_claim(argv[2])"), wland.index("\tpm_init();"))
        self.assertLess(wland.index('!strcmp(argv[1], "open-safari")'), wland.index("\tpm_init();"))
        self.assertIn('if (!strcmp(c, "up-once")) {\n\t\treturn up(0);', wland)
        bridge = (self.output / "bridge.c").read_text()
        self.assertIn("network_attempts < 10", bridge)
        self.assertLess(bridge.index("bridge_send(FW_HELLO"), bridge.index("network_configured = pclm10_wifi_network_config()"))
        self.assertIn("-framework CoreFoundation", (self.output / "build.sh").read_text())
        with self.assertRaises(FileExistsError):
            prepare(ROOT / "references/ios-flame", self.output, "fixture-wifi")
        with self.assertRaises(ValueError):
            prepare(ROOT / "references/ios-flame", self.output.parent / "empty", "")

    @unittest.skipUnless(shutil.which("cc"), "RMTFS boot identity test requires a host C compiler")
    def test_rmtfs_never_reuses_an_address_from_another_phone_boot(self):
        text = (self.output / "rmtfs.c").read_text()
        initializer = text[text.index("#define BUF_SIZE"):text.index("\nstatic void reply")]
        source = r'''
#include <assert.h>
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include "rmtfs.h"
#include "scm.h"
#define RMTFS_DIR "."
static const char *boot_id = "AAAAAAAA-AAAA-4AAA-8AAA-AAAAAAAAAAAA";
static unsigned allocations, assignments;
static int fail_identity;
static int sysctlbyname(const char *name, void *out, size_t *length, void *unused, size_t size) {
    (void)unused; (void)size; assert(!strcmp(name, "kern.bootsessionuuid"));
    if (fail_identity) return -1;
    size_t n = strlen(boot_id) + 1; assert(*length >= n);
    memcpy(out, boot_id, n); *length = n; return 0;
}
static uint64_t pm_alloc(uint64_t size, uint64_t align) {
    assert(size == 0x202000 && align == 0x1000);
    return 0xce000000ull + (++allocations) * 0x400000ull;
}
int hyp_assign(uint64_t pa, uint64_t size, const uint32_t *src, int ns,
               const uint32_t *dst, int nd) {
    assert(pa == 0xce001000ull + allocations * 0x400000ull && size == 0x200000);
    assert(ns == 1 && src[0] == VMID_HLOS && nd == 2 && dst[1] == VMID_MSS_MSA);
    assignments++; return 0;
}
int qrtr_new_server(uint32_t service, uint32_t version, uint32_t instance, uint32_t port) {
    assert(service == RMTFS_SERVICE && version == 1 && !instance && port == RMTFS_PORT);
    return 0;
}
''' + initializer + r'''
static void reset_process(void) {
    for (unsigned i = 0; i < NPARTS; ++i) {
        if (fds[i] >= 0) assert(!close(fds[i]));
        fds[i] = -1;
    }
    buf_pa = 0;
}
static void cache(const char *identity, uint64_t address) {
    FILE *f = fopen(".buffer", "w"); assert(f);
    assert(fprintf(f, "%s %llx\n", identity, (unsigned long long)address) > 0);
    assert(!fclose(f));
}
int main(void) {
    for (unsigned i = 0; i < NPARTS; ++i) {
        int fd = open(parts[i].file, O_CREAT | O_WRONLY, 0600); assert(fd >= 0); assert(!close(fd));
    }
    cache("0", 0xce26d000);  /* legacy boottime cache */
    assert(!rmtfs_init() && allocations == 1 && assignments == 1);
    uint64_t first = buf_pa; reset_process();
    assert(!rmtfs_init() && allocations == 1 && assignments == 1 && buf_pa == first);
    reset_process();
    boot_id = "BBBBBBBB-BBBB-4BBB-8BBB-BBBBBBBBBBBB";
    assert(!rmtfs_init() && allocations == 2 && assignments == 2 && buf_pa != first);
    reset_process();
    cache(boot_id, 0xce26d001);  /* malformed alignment */
    assert(!rmtfs_init() && allocations == 3); reset_process();
    cache(boot_id, 0x100000000ull);  /* unsupported physical address */
    assert(!rmtfs_init() && allocations == 4); reset_process();
    fail_identity = 1; assert(rmtfs_init() == -1 && allocations == 4); reset_process();
    fail_identity = 0; boot_id = "invalid";
    assert(rmtfs_init() == -1 && allocations == 4); reset_process();
}
'''
        path = self.output.parent / "rmtfs-test.c"
        executable = self.output.parent / "rmtfs-test"
        path.write_text(source)
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-fsanitize=address,undefined", "-I" + str(self.output),
                        str(path), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], cwd=self.output.parent, check=True)

    @unittest.skipUnless(shutil.which("cc"), "C allocator test requires a host C compiler")
    def test_pd_domain_counts_and_pagination_on_the_qmi_wire(self):
        source = r'''
#include <assert.h>
#include <string.h>
#include "pdmapper.c"
static uint8_t reply[8192];
static uint32_t reply_size;
int qrtr_new_server(uint32_t service, uint32_t version, uint32_t instance, uint32_t port) {
    (void)service; (void)version; (void)instance; (void)port; return 0;
}
int qrtr_send(uint32_t type, uint32_t source, uint32_t node, uint32_t port,
              const void *payload, uint32_t size) {
    assert(type == QRTR_TYPE_DATA && source == PDMAPPER_PORT && node == 0 && port == 123);
    assert(size <= sizeof(reply)); memcpy(reply, payload, size); reply_size = size; return 0;
}
static void query(const char *name, uint32_t offset, unsigned total, unsigned count) {
    struct qmi_buf request; struct qmi_msg response;
    struct qrtr_hdr header = { .src_node = 0, .src_port = 123 };
    qmi_start(&request, QMI_REQUEST, 42, GET_DOMAIN_LIST);
    qmi_tlv(&request, 1, name, (uint16_t)strlen(name)); qmi_tlv_u32(&request, 0x10, offset);
    pdmapper_handle(&header, request.b, (uint32_t)qmi_finish(&request));
    assert(!qmi_parse(reply, reply_size, &response) && response.txn == 42);
    uint16_t length, actual_total;
    const uint8_t *data = qmi_get(&response, 0x10, &length);
    assert(data && length == 2); memcpy(&actual_total, data, 2); assert(actual_total == total);
    data = qmi_get(&response, 0x12, &length); assert(data && length >= 1 && data[0] == count);
    size_t pos = 1;
    for (unsigned i = 0; i < count; ++i) {
        assert(pos < length); unsigned namesize = data[pos++]; assert(pos + namesize + 9 <= length);
        assert(namesize > 0 && !memcmp(data + pos, "msm/modem/", 10)); pos += namesize;
        uint32_t instance; memcpy(&instance, data + pos, 4); assert(instance == 180); pos += 9;
    }
    assert(pos == length);
}
int main(void) {
    assert(!pdmapper_init());
    query("tms/servreg", 0, 2, 2); query("tms/servreg", 1, 2, 1);
    query("tms/servreg", 2, 2, 0); query("wlan/fw", 0, 1, 1);
    query("tms/pdr_enabled", 0, 1, 1); query("tms/pdr_enabled", 1, 1, 0);
    query("missing/service", 0, 0, 0); query("wlan/fw", 0xffffffffu, 1, 0);
    return 0;
}
'''
        test = self.output.parent / "pd-test.c"
        executable = self.output.parent / "pd-test"
        test.write_text(source, encoding="utf-8")
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                        "-ftrivial-auto-var-init=pattern", "-I" + str(self.output),
                        str(test), str(self.output / "qmi.c"), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], check=True)

    @unittest.skipUnless(shutil.which("cc"), "C allocator test requires a host C compiler")
    def test_dma_pool_rejects_high_addresses_and_exhaustion(self):
        radio = (self.output / "radio.c").read_text()
        start = radio.index("static uint64_t pool_alloc(uint64_t size)")
        end = radio.index("\n}", start) + 2
        source = r'''
#include <assert.h>
#include <stdint.h>
#define POOL_SIZE 0x01000000ull
#define LOG(...) ((void)0)
static uint64_t pool_pa, pool_next, supplied;
static unsigned allocs, frees, zeroes, failures;
static uint64_t pm_alloc(uint64_t size, uint64_t align) {
    assert(size == POOL_SIZE && align == 0x4000); allocs++;
    if (failures) { failures--; return 0; }
    return supplied;
}
static void pm_free(uint64_t pa) { assert(pa == supplied); frees++; }
static void pool_zero(uint64_t pa, uint64_t size) {
    assert(pa >= pool_pa && size && pa + size <= pool_pa + POOL_SIZE); zeroes++;
}
''' + radio[start:end] + r'''
int main(void) {
    assert(!pool_alloc(0) && !pool_alloc(UINT64_MAX) && !allocs);
    supplied = 0xc1000000;
    assert(pool_alloc(1) == supplied);
    assert(pool_alloc(POOL_SIZE - 0x1000) == supplied + 0x1000);
    assert(!pool_alloc(1) && allocs == 1 && zeroes == 2);
    pool_pa = pool_next = 0; supplied = 0x100000000ull;
    assert(!pool_alloc(4) && frees == 1 && !pool_pa);
    supplied = 0;
    assert(!pool_alloc(4) && frees == 1 && zeroes == 2 && allocs == 5);
    supplied = 0xc2000000; failures = 1;
    assert(pool_alloc(4) == supplied && !failures && allocs == 7 && zeroes == 3);
    pool_pa = pool_next = 0; supplied = 0;
    assert(!pool_alloc(4) && allocs == 10 && zeroes == 3);
    return 0;
}
'''
        test = self.output.parent / "pool.c"
        executable = self.output.parent / "pool-test"
        test.write_text(source, encoding="utf-8")
        subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(test), "-o", str(executable)], check=True)
        subprocess.run([str(executable)], check=True)


if __name__ == "__main__":
    unittest.main()
