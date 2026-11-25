import importlib.util
import hashlib
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "gpu_userland", ROOT / "device/renoace/kernel-builder/build-gpu-userland.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


def macho():
    header = struct.pack("<8I", 0xfeedfacf, 0x100000c, 0, 8, 2, 40, 0, 0)
    version = struct.pack("<6I", 0x32, 24, 2, 0x100000, 0x100500, 0)
    code = header + version + struct.pack("<4I", 0x1d, 16, 72, 100)
    directory = (struct.pack(">9I4BI", 0xfade0c02, 80, 0x20001, 2, 48, 44, 0, 1, 72,
                             32, 2, 0, 12, 0) + b"gpu\0" + hashlib.sha256(code).digest())
    signature = struct.pack(">5I", 0xfade0cc0, 100, 1, 0, 20) + directory
    return code + signature


class GPUUserlandTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("rustc"), "requires native Rust compiler")
    def test_resolve_bindings_keep_all_targets_filters_and_texture_owners(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            production = (ROOT / "device/renoace/kernel-builder/pclm10_metal_resolve.rs").read_text()
            production = production[:production.index('#[unsafe(no_mangle)]')]
            source = output / "resolve.rs"
            source.write_text(r'''
#![allow(private_interfaces)]
type Texture = std::rc::Rc<u32>;
struct NmbTexture(Texture);
fn get<T>(p: *const T) -> Result<&'static T, String> {
    unsafe { p.as_ref().ok_or("null".into()) }
}
fn e(stage: &str) -> impl Fn(String) -> String + '_ {
    move |why| format!("{stage}: {why}")
}
mod metal2vulkan_runtime {
    #[derive(Default, Debug, PartialEq)]
    pub struct Filter(pub u64);
    impl Filter {
        pub fn from_raw(raw: u64) -> Result<Self,String> {
            if raw <= 2 { Ok(Self(raw)) } else { Err("undefined".into()) }
        }
    }
    pub type MultisampleDepthResolveFilter = Filter;
    pub type MultisampleStencilResolveFilter = Filter;
}
#[derive(Default)]
struct Attachment {
    resolve_texture: Option<Texture>, resolve_level: u64, resolve_slice: u64,
    resolve_depth_plane: u64, depth_resolve_filter: metal2vulkan_runtime::Filter,
    stencil_resolve_filter: metal2vulkan_runtime::Filter, load: u64, store: u64,
}
struct RenderPassDescriptor {
    color_attachments: [Attachment;8], depth_attachment: Attachment, stencil_attachment: Attachment,
}
''' + production + r'''
fn main() {
    let mut texture = NmbTexture(std::rc::Rc::new(42));
    let mut make = |index| NmbPassResolve {texture: &mut texture, level: index,
        slice: index+10, depth_plane: index+20, filter: 0};
    let mut resolves = NmbRenderPassResolves {colors: std::array::from_fn(|i| make(i as u64)),
        depth: make(8), stencil: make(9)};
    resolves.depth.filter = 2; resolves.stencil.filter = 1;
    let mut pass = RenderPassDescriptor {color_attachments: std::array::from_fn(|_| Attachment::default()),
        depth_attachment: Attachment::default(), stencil_attachment: Attachment::default()};
    pass.depth_attachment.load=7; pass.depth_attachment.store=8;
    pclm10_apply_resolves(&mut pass, &resolves).unwrap();
    for (i, a) in pass.color_attachments.iter().chain([&pass.depth_attachment,&pass.stencil_attachment]).enumerate() {
        assert_eq!((a.resolve_level,a.resolve_slice,a.resolve_depth_plane), (i as u64,i as u64+10,i as u64+20));
        assert_eq!(**a.resolve_texture.as_ref().unwrap(), 42);
    }
    assert_eq!((pass.depth_attachment.load,pass.depth_attachment.store),(7,8));
    assert_eq!(pass.depth_attachment.depth_resolve_filter.0, 2);
    assert_eq!(pass.stencil_attachment.stencil_resolve_filter.0, 1);
    assert_eq!(std::rc::Rc::strong_count(&texture.0), 11);
    resolves.depth.filter=255;
    assert!(pclm10_apply_resolves(&mut pass,&resolves).unwrap_err().contains("depth resolve filter"));
    resolves.depth.filter=0; resolves.stencil.filter=255;
    assert!(pclm10_apply_resolves(&mut pass,&resolves).unwrap_err().contains("stencil resolve filter"));
    drop(pass); assert_eq!(std::rc::Rc::strong_count(&texture.0),1);
}
''')
            executable = output / "resolve"
            subprocess.run(["rustc", "--edition=2024", "-Dwarnings", str(source), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    @unittest.skipUnless(shutil.which("c++"), "requires native C++ compiler")
    def test_sampler_lod_override_preserves_filters_and_original_descriptor(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            text = builder.prepare_native_frontend(
                ROOT / "references/ios-flame/phone/metal2/NativeBridgeMetalFrontend.mm",
                output / "native.mm").read_text()
            first = text.index("NmbSamplerDescriptor descriptor=_descriptor;")
            last = text.index("if(!handle)return nil;", first)
            source = output / "sampler.cc"
            source.write_text(r'''
#include <cassert>
#include <cfloat>
#include <cstring>
#include "NativeMetalObjects.h"
static NmbDevice *gDevice;
static NmbSamplerDescriptor _descriptor, received;
static bool reject;
extern "C" NmbSampler *nmb_sampler_new(NmbDevice *device, const NmbSamplerDescriptor *d) {
    assert(device == gDevice); received = *d;
    return reject ? nullptr : reinterpret_cast<NmbSampler *>(&received);
}
static NmbSampler *variant(float minimum, float maximum) {
''' + text[first:last] + r'''
    return handle;
}
int main(void) {
    _descriptor = {1,0,2,2,3,4,1,1,16,7,1,2,9};
    const auto original = _descriptor;
    const float ranges[][2] = {{0,0}, {0,7}, {3,4}, {0,FLT_MAX}};
    for (const auto &range : ranges) {
        auto expected = original; expected.lod_min = range[0]; expected.lod_max = range[1];
        assert(variant(range[0], range[1]));
        assert(memcmp(&received, &expected, sizeof expected) == 0);
        assert(memcmp(&_descriptor, &original, sizeof original) == 0);
    }
    reject = true; assert(!variant(0,1));
}
''')
            executable = output / "sampler"
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined",
                            "-I" + str(ROOT / "references/ios-flame/phone/metal2/bridge"),
                            str(source), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_legacy_angle_gate_preserves_the_existing_family_answer(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "native.mm"
            builder.prepare_native_frontend(
                ROOT / "references/ios-flame/phone/metal2/NativeBridgeMetalFrontend.mm", output)
            text = output.read_text()
            start = text.index("- (BOOL)supportsFeatureSet:(MTLFeatureSet)set {")
            body = text[text.index("{", start):text.index("\n}", start) + 2]
            self.assertEqual(body.count("[(id<MTLDevice>)self supportsFamily:MTLGPUFamilyApple3]"), 1)
            body = body.replace("[(id<MTLDevice>)self supportsFamily:MTLGPUFamilyApple3]",
                                "family_answer(MTLGPUFamilyApple3)")
            fixture = Path(directory) / "legacy.c"
            fixture.write_text(r'''
#include <assert.h>
#include <stdint.h>
#define MTLFeatureSet_iOS_GPUFamily3_v1 4
#define MTLGPUFamilyApple3 1003
static int supported, queries;
static int family_answer(uint64_t family) {
    assert(family == 1003); queries++; return supported;
}
static int legacy(uint64_t set)
''' + body + r'''
int main(void) {
    for (supported = 0; supported < 2; supported++) {
        for (uint64_t set = 0; set < 32; set++) {
            queries = 0;
            assert(legacy(set) == (set == 4 && supported));
            assert(queries == (set == 4));
        }
        assert(!legacy(10000) && !legacy(UINT64_MAX));
    }
    return 0;
}
''')
            executable = Path(directory) / "legacy"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(fixture), "-o", str(executable)],
                           check=True)
            subprocess.run([str(executable)], check=True)

    @unittest.skipUnless(shutil.which("c++"), "requires native C++ compiler")
    def test_webkit_pipeline_journal_is_bounded_and_preserves_disk_log(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            text = builder.prepare_native_frontend(
                ROOT / "references/ios-flame/phone/metal2/NativeBridgeMetalFrontend.mm",
                output / "NativeBridgeMetalFrontend.mm").read_text()
            first = text.index("static void journal(const std::string &line)")
            last = text.index("\n}", first) + 2
            source = output / "journal.cc"
            source.write_text(r'''
#include <cassert>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>
static std::mutex gJournalLock;
static std::string gJournalPath = "pipelines.log";
static const char *program = "backboardd";
static std::vector<std::string> rows;
static const char *fake_getprogname(void) { return program; }
extern "C" void sm2_logs(const char *line) { rows.emplace_back(line); }
#define getprogname fake_getprogname
''' + text[first:last] + r'''
int main(void) {
    journal("S other"); assert(rows.empty());
    program = "com.apple.WebKit.GPU";
    std::string payload(1020, 'x'); journal(payload);
    assert(rows.size() == 3);
    assert(rows[0].find("journal 0 ") == 0 && rows[1].find("journal 500 ") == 0);
    assert(rows[2].find("journal 1000 ") == 0);
    std::string joined;
    for (const auto &row : rows) {
        assert(row.size() < 550);
        joined += row.substr(row.find(' ', 8) + 1);
    }
    assert(joined == payload);
    FILE *file = fopen(gJournalPath.c_str(), "r"); assert(file);
    char bytes[2048]; size_t count = fread(bytes, 1, sizeof bytes, file); fclose(file);
    assert(std::string(bytes, count) == "S other\n" + payload + "\n");
    gJournalPath.clear(); journal("unavailable"); assert(rows.size() == 3);
}
''')
            executable = output / "journal"
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-pthread",
                            "-fsanitize=address,undefined", str(source), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], cwd=output, check=True)

    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_device_open_timer_ignores_network_clock_correction(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            text = builder.prepare_frontend(
                ROOT / "references/ios-flame/phone/metal2/SweetMetal2.mm",
                output / "SweetMetal2.mm").read_text()
            began, = [line.strip() for line in text.splitlines() if " t0 = " in line]
            elapsed, = [line.split(", cache,")[0].strip() for line in text.splitlines()
                        if ", cache, device" in line]
            source = output / "timer.c"
            source.write_text(r'''
#include <assert.h>
#include <stdint.h>
#define CLOCK_UPTIME_RAW 4
static uint64_t uptime = 1000000000;
static double wall;
uint64_t clock_gettime_nsec_np(int clock) { assert(clock == CLOCK_UPTIME_RAW); return uptime; }
double CFAbsoluteTimeGetCurrent(void) { return wall; }
static double measure(double corrected_wall, uint64_t duration) {
''' + began + r'''
    wall = corrected_wall; uptime += duration;
    return ''' + elapsed + r''';
}
int main(void) {
    assert(measure(1794600439, 3500000) == 3.5);
    assert(measure(0, 1250000) == 1.25);
}
''')
            executable = output / "timer"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(source), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_profile_reports_existing_timers_without_dumping_other_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            text = builder.prepare_frontend(
                ROOT / "references/ios-flame/phone/metal2/SweetMetal2.mm",
                output / "SweetMetal2.mm").read_text()
            first = text.index("char telemetry[8192], *save = NULL;")
            self.assertEqual(text.count("sleep(10);"), 1)
            self.assertLess(text.index("sleep(10);"), first)
            end = 'sm2_log("profile %s", row);'
            block = text[first:text.index(end, first) + len(end)]
            source = output / "profile.c"
            source.write_text(r'''
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static const char *rows;
static const char *program;
static const char *getprogname(void) { return program; }
static unsigned logs;
static size_t native_bridge_metal_telemetry(char *out, size_t size) {
    int n = snprintf(out, size, "%s", rows); assert(n >= 0 && (size_t)n < size);
    return (size_t)n;
}
static void sm2_log(const char *format, ...) {
    assert(!strcmp(format, "profile %s"));
    va_list args; va_start(args, format);
    const char *row = va_arg(args, const char *);
    assert(strchr("TGJVKEA", row[0]) && row[0] && !strchr(row, '\n'));
    if (row[0] == 'K' || row[0] == 'E' || row[0] == 'A') assert(!strcmp(program, "backboardd"));
    logs++; va_end(args);
}
static void poll_profile(void) {
''' + block + r'''
}
int main(void) {
    const char *programs[] = {"backboardd", "SpringBoard", "MobileSafari",
        "com.apple.WebKit.GPU", "com.apple.WebKit.WebContent", "other"};
    for (unsigned i = 0; i < sizeof(programs) / sizeof(programs[0]); ++i) {
        program=programs[i]; logs=0;
        rows="S summary\nT pipeline 3\nG complete 4\nJ waiting 5\nV driver 6\n"
            "K17 ctc=42us\nE17 age=10us scheduled=20us\nA wall draw n=3 us=21 max=7\nP warning\n\n";
        poll_profile(); assert(logs == (i == 0 ? 7 : 4));
        logs=0;rows="A wall tail n=1 us=10 max=10\n";
        poll_profile(); assert(logs == (i == 0 ? 1 : 0));
        unsigned before=logs;
        rows=""; poll_profile(); assert(logs == before);
        rows="P other\nS summary\n"; poll_profile(); assert(logs == before);
    }
}
''')
            executable = output / "profile"
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(source), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_console_logger_does_not_keep_startup_file_descriptors(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            text = builder.prepare_frontend(
                ROOT / "references/ios-flame/phone/metal2/SweetMetal2.mm",
                output / "SweetMetal2.mm").read_text()
            logger = text[text.index('extern "C" void sm2_logs'):
                          text.index("static void sm2_log(")].replace('extern "C" ', "")
            source = output / "logger.c"
            source.write_text(r'''
#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
static bool live[8], missing;
static unsigned writes, opens, closes;
static const char *getprogname(void) {return "backboardd";}
static int log_open(const char *name, int flags) {
    (void)flags; opens++;
    assert(!strcmp(name,"/dev/console") || !strcmp(name,"/var/local/mtl2.log"));
    if(missing && !strcmp(name,"/var/local/mtl2.log"))return -1;
    for(int i=3;i<8;i++)if(!live[i]){live[i]=true;return i;}
    assert(0);return -1;
}
static ssize_t log_write(int fd, const void *p, size_t n) {
    assert(fd>=3 && fd<8 && live[fd] && n<=699 && !memcmp(p,"MTL2[",5));
    writes++;return (ssize_t)n;
}
static int log_close(int fd) {assert(fd>=3 && fd<8 && live[fd]);live[fd]=false;closes++;return 0;}
#define open log_open
#define write log_write
#define close log_close
''' + logger + r'''
int main(void) {
    sm2_logs("first");assert(opens==2 && writes==2 && closes==2);
    for(unsigned i=0;i<8;i++)assert(!live[i]);
    missing=true;sm2_logs("after startup descriptor cleanup");
    assert(opens==4 && writes==3 && closes==3);
    missing=false;char long_message[1024];memset(long_message,'x',1023);long_message[1023]=0;
    sm2_logs(long_message);assert(opens==6 && writes==5 && closes==5);
    for(unsigned i=0;i<8;i++)assert(!live[i]);
}
''')
            executable = output / "logger"
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(source), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    @unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
    def test_compositors_are_enabled_and_other_clients_keep_the_existing_list_policy(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            text = builder.prepare_frontend(
                ROOT / "references/ios-flame/phone/metal2/SweetMetal2.mm",
                output / "SweetMetal2.mm").read_text()
            listed = text[text.index("static bool listed(void)"):
                          text.index("@interface _MTLDevice")]
            first = text.index('if (device && strcmp(getprogname(), "backboardd")')
            last = text.index("\n\t\t\tclass_replaceMethod", first)
            xr_condition = text[first + 4:last].strip()
            self.assertTrue(xr_condition.endswith(")"))
            xr_condition = xr_condition[:-1]
            source = output / "clients.c"
            source.write_text(r'''
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
static const char *program, *allow;
static unsigned opens;
static const char *getprogname(void) { return program; }
static FILE *policy(const char *path, const char *mode) {
    assert(!strcmp(path, "/var/local/mtl2-clients") && !strcmp(mode, "r"));
    opens++;
    if (!allow) return NULL;
    FILE *file = tmpfile(); assert(file);
    assert(fputs(allow, file) >= 0); rewind(file); return file;
}
#define fopen policy
''' + listed + "\nstatic bool forces_xr10(bool device) { return " + xr_condition + "; }\n" + r'''
int main(void) {
    program="backboardd"; assert(listed() && !opens);
    assert(!forces_xr10(true));
    program="SpringBoard"; assert(listed() && !opens);
    assert(!forces_xr10(true));
    program="UnlistedApp"; assert(!listed() && opens==1);
    allow="SomeApp AnotherApp"; assert(!listed());
    program="SomeApp"; assert(listed());
    assert(forces_xr10(true) && !forces_xr10(false));
    allow="* -SomeApp"; assert(!listed());
    program="AnotherApp"; assert(listed());
    allow="-AnotherApp *"; assert(!listed());
    const char *browsers[] = {"MobileSafari", "com.apple.WebKit.GPU", "com.apple.WebKit.WebContent"};
    for (unsigned i=0; i<3; i++) {
        program=browsers[i];
        assert(!forces_xr10(true));
        allow=NULL; assert(listed());
        allow="UnrelatedApp"; assert(listed());
        char denied[96]; assert(snprintf(denied, sizeof(denied), "-%s *", program) > 0);
        allow=denied; assert(!listed());
    }
    return 0;
}
''')
            executable = output / "clients"
            subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(source), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], check=True)

    @unittest.skipUnless((ROOT / "references/ios-flame/phone/metal2/SweetMetal2.mm").is_file(),
                         "requires pinned Metal frontend sources")
    def test_prepared_diagnostics_preserve_upstream_and_reject_unrecognized_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            for prepare, name in ((builder.prepare_frontend, "SweetMetal2.mm"),
                                  (builder.prepare_probe, "m2vtest.c")):
                source = ROOT / "references/ios-flame/phone/metal2" / name
                original = source.read_bytes()
                destination = prepare(source, output / name)
                self.assertEqual(source.read_bytes(), original)
                self.assertNotEqual(destination.read_bytes(), original)
                if name == "m2vtest.c":
                    self.assertIn('freopen("/dev/null", "w", stdout)', destination.read_text())
                    self.assertNotIn("dup2(", destination.read_text())
                changed = output / "unrecognized"
                changed.write_text("different upstream layout")
                with self.assertRaises(ValueError):
                    prepare(changed, destination)

    @unittest.skipUnless(shutil.which("c++"), "requires host C++ compiler")
    def test_kernel_wire_abi_and_optional_records(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "abi.cc"
            source.write_text('#include "NativeAdrenoABI.h"\n')
            subprocess.run(["c++", "-std=c++17", "-fsyntax-only",
                            "-I" + str(ROOT / "device/renoace/kernel-builder"), str(source)], check=True)

    def test_accepts_ios16_bundle_with_bounded_code_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "SweetMetal2"
            path.write_bytes(macho())
            self.assertEqual(builder.check_macho(path, 8)["bytes"], 172)
            with self.assertRaisesRegex(ValueError, "resource hash"):
                builder.check_macho(path, 8, {1: b"missing Info.plist seal"})

    def test_rejects_wrong_target_and_truncated_or_fake_signature(self):
        original = macho()
        variants = [original[:31], original[:-1], original[:-1] + bytes([original[-1] ^ 1])]
        for offset, value in ((4, 0x1000007), (12, 2), (44, 0x110000),
                              (64, 71), (88, 5000), (92, 63), (96, 0xfade0b01)):
            data = bytearray(original)
            struct.pack_into(">I" if offset >= 72 else "<I", data, offset, value)
            variants.append(data)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "SweetMetal2"
            for data in variants:
                with self.subTest(size=len(data), data=bytes(data[:32])):
                    path.write_bytes(data)
                    with self.assertRaises(ValueError):
                        builder.check_macho(path, 8)


if __name__ == "__main__":
    unittest.main()
