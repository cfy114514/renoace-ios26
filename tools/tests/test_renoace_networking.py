from pathlib import Path
import ast
from html.parser import HTMLParser
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
class NetworkTests(unittest.TestCase):
    def test_local_page_has_valid_gradient_colors_and_canvas_dimensions(self):
        source = (ROOT / "device/renoace/wifi/browser-probe.c").read_text()
        block = source.split("static const char page[] =", 1)[1].split("\n\nstatic double", 1)[0]
        page = "".join(ast.literal_eval(token) for token in re.findall(r'"(?:[^"\\]|\\.)*"', block))
        elements = []

        class Parser(HTMLParser):
            def handle_starttag(self, tag, attrs):
                elements.append((tag, dict(attrs)))

        Parser().feed(page)
        self.assertEqual([attrs["stop-color"] for tag, attrs in elements if tag == "stop"],
                         ["orange", "blue"])
        self.assertEqual([attrs for tag, attrs in elements if tag == "canvas"],
                         [{"id": "c2", "width": "240", "height": "80"},
                          {"id": "scaled", "width": "480", "height": "160"},
                          {"id": "promoted", "width": "240", "height": "80"},
                          {"id": "cg", "width": "240", "height": "80"}])
        self.assertIn("#promoted{transform:translateZ(0);will-change:transform}", page)
        self.assertEqual([attrs["id"] for tag, attrs in elements if tag == "img"], ["mirror"])

    def compile_and_run(self, source, cases=("",)):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "test.c").write_text(source)
            executable = path / "test"
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", str(path / "test.c"),
                            "-o", str(executable)], check=True)
            for case in cases:
                subprocess.run([str(executable), case], check=True)

    def test_network_privileges_require_platform_signature_and_exact_boolean_entitlement(self):
        production = (ROOT / "device/renoace/wifi/network-privileges.c").read_text()
        self.compile_and_run(r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <string.h>
#define PRIV_NET_PRIVILEGED_SOCKET_DELEGATE 10001
#define PRIV_NET_VALIDATED_RESOLVER 10014
struct process { int platform; const char *key; int value; };
typedef struct process *proc_t;
static struct process process;
static proc_t current_proc(void) { return &process; }
static int csproc_get_platform_binary(proc_t p) { return p->platform; }
static void *sweet_proc_entitlements(proc_t p) { return p->key ? p : NULL; }
static bool sweet_entitlements_bool(const void *object, const char *key) {
    const struct process *p = object;
    return p && p->value == 1 && !strcmp(p->key, key);
}
''' + production + r'''
int main(void) {
    const char *keys[] = { "com.apple.private.network.socket-delegate",
                          "com.apple.private.validated-resolver" };
    const int privileges[] = { 10001, 10014 };
    for (unsigned i = 0; i < 2; i++) {
        process = (struct process){ 1, keys[i], 1 };
        assert(pclm10_network_priv_grant(privileges[i]) == 0);
        assert(pclm10_network_priv_grant(privileges[1-i]) == EPERM);
        assert(pclm10_network_priv_grant(10002) == EPERM);
        assert(pclm10_network_priv_grant(1002) == EPERM);
        process.platform = 0;
        assert(pclm10_network_priv_grant(privileges[i]) == EPERM);
        process.platform = 1; process.value = 0;
        assert(pclm10_network_priv_grant(privileges[i]) == EPERM);
        process.value = 2; /* A truthy non-boolean must not pass. */
        assert(pclm10_network_priv_grant(privileges[i]) == EPERM);
        process.value = 1; process.key = NULL;
        assert(pclm10_network_priv_grant(privileges[i]) == EPERM);
    }
    return 0;
}
''')

    def test_probe_waits_for_en0_dhcp_and_never_blocks_or_repeats_after_success(self):
        text = (ROOT / "device/renoace/wifi/network-config.c").read_text()
        production = text[text.index("static void pclm10_wifi_nettest_poll(void)"):]
        self.compile_and_run(r'''
#include <assert.h>
#include <arpa/inet.h>
#include <errno.h>
#include <ifaddrs.h>
#include <spawn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
static uint64_t clock_ms;
static time_t epoch = 1794615000;
static time_t fake_time(time_t *out) { (void)out; return epoch; }
static uint64_t link_ms(void) { return clock_ms; }
static struct sockaddr_in address;
static struct ifaddrs interface;
static int fail_addresses, fail_spawn, finished, auto_reap, starts, frees, queries;
static char *diagnostics;
static char *fake_getenv(const char *name) {
    assert(!strcmp(name, "PCLM10_NETTEST")); return diagnostics;
}
static int fake_getifaddrs(struct ifaddrs **out) {
    queries++;
    if (fail_addresses) return -1;
    *out = &interface; return 0;
}
static void fake_freeifaddrs(struct ifaddrs *value) { assert(value == &interface); frees++; }
static int fake_spawn(pid_t *pid, const char *path, const void *actions,
                      const void *attrs, char *const args[], char *const env[]) {
    (void)env;
    assert(!actions && !attrs && !strcmp(path, "/var/local/bin/wland"));
    assert(!strcmp(args[0], path) && !args[2]);
    assert(!strcmp(args[1], diagnostics ? "nettest" : "net-clock"));
    starts++;
    if (fail_spawn) return EAGAIN;
    *pid = 42; return 0;
}
static pid_t fake_waitpid(pid_t pid, int *status, int options) {
    assert(pid == 42 && options == WNOHANG);
    if (!finished) return 0;
    if (auto_reap) { errno = ECHILD; return -1; }
    *status = 0; return pid;
}
#define getifaddrs fake_getifaddrs
#define freeifaddrs fake_freeifaddrs
#define posix_spawn fake_spawn
#define waitpid fake_waitpid
#define getenv fake_getenv
#define time fake_time
''' + production + r'''
static void tick(void) { clock_ms += 2000; pclm10_wifi_nettest_poll(); }
int main(int argc, char **argv) {
    (void)argc;
    auto_reap = !strcmp(argv[1], "auto-reap");
    tick(); tick(); assert(!queries && !starts);
    diagnostics = "apple";
    if (!strcmp(argv[1], "clock")) { diagnostics = NULL; epoch = 98; }
    interface.ifa_name = "other0";
    interface.ifa_addr = (struct sockaddr *)&address;
    address.sin_family = AF_INET;
    fail_addresses = 1; tick(); assert(!starts && !frees);
    fail_addresses = 0;
    tick(); assert(!starts);
    interface.ifa_name = "en0"; interface.ifa_addr = NULL;
    tick(); tick(); assert(!starts);
    interface.ifa_addr = (struct sockaddr *)&address;
    const uint32_t invalid[] = { 0, 0xffffffff, 0xa9fe0102, 0x7f000001 };
    for (unsigned i = 0; i < 4; i++) {
        address.sin_addr.s_addr = htonl(invalid[i]);
        tick(); tick(); tick(); assert(!starts);
    }
    address.sin_addr.s_addr = htonl(0xc0a81f6d);
    interface.ifa_name = "other0";
    tick(); tick(); tick(); assert(!starts);
    interface.ifa_name = "en0"; interface.ifa_addr = NULL;
    tick(); tick(); tick(); assert(!starts);
    interface.ifa_addr = (struct sockaddr *)&address;
    tick(); tick(); assert(!starts);
    fail_spawn = !strcmp(argv[1], "spawnfail");
    tick(); assert(starts == 1);
    int after_start = queries;
    tick(); tick();
    if (fail_spawn) {
        assert(starts == 3);
        for (int i = 0; i < 20; i++) tick();
        assert(starts == 3);
    } else {
        assert(starts == 1 && queries == after_start);
        finished = 1; tick();
        for (int i = 0; i < 20; i++) tick();
        assert(starts == 1 && queries == after_start);
    }
    assert(frees == queries - 1);
    return 0;
}
''', cases=("success", "auto-reap", "spawnfail", "clock"))

    def test_browser_diagnostic_selects_only_fixed_test_urls(self):
        text = (ROOT / "device/renoace/wifi/nettest.m").read_text()
        first = text.index("static const char *\npclm10_wifi_browser_url(void)")
        last = text.index("\n}", first) + 2
        self.compile_and_run(r'''
#include <assert.h>
#include <string.h>
static char *mode;
static char *fake_getenv(const char *name) {
    assert(!strcmp(name, "PCLM10_NETTEST")); return mode;
}
#define getenv fake_getenv
''' + text[first:last] + r'''
int main(void) {
    const char *apple = "https://www.apple.com/library/test/success.html";
    assert(!strcmp(pclm10_wifi_browser_url(), apple));
    mode = "apple"; assert(!strcmp(pclm10_wifi_browser_url(), apple));
    mode = "bing"; assert(!strcmp(pclm10_wifi_browser_url(), "https://www.bing.com/"));
    mode = "baidu"; assert(!strcmp(pclm10_wifi_browser_url(), "https://www.baidu.com/"));
    mode = "local"; assert(!strcmp(pclm10_wifi_browser_url(), "http://127.0.0.1:47680/"));
    mode = "https://unrelated.invalid/"; assert(!strcmp(pclm10_wifi_browser_url(), apple));
    return 0;
}
''')

    def test_safari_restarts_only_after_a_successful_explicit_enable(self):
        text = (ROOT / "device/renoace/wifi/nettest.m").read_text()
        first = text.index("static void pclm10_wifi_prepare_safari(void)")
        last = text.index("\n}", first) + 2
        self.compile_and_run(r'''
#include <assert.h>
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/wait.h>
static int scenario, starts, waits, terminations;
static char *fake_getenv(const char *key) {
    assert(!strcmp(key,"PCLM10_SAFARI_METAL"));
    return scenario == 0 ? NULL : scenario == 1 ? "restore" : "enable";
}
static void fake_signal(int sig, void (*action)(int)) {
    assert(sig == SIGCHLD && action == SIG_DFL);
}
static int fake_spawn(pid_t *pid, const char *path, void *a, void *b,
                      char *const args[], char *const env[]) {
    assert(!a && !b && env);
    assert(!strcmp(path,"/var/local/bin/wland") && !strcmp(args[1],"safari-gpu"));
    assert(!strcmp(args[2],scenario == 1 ? "restore" : "enable") && !args[3]);
    starts++;
    *pid = 42;
    return scenario == 3 ? EAGAIN : 0;
}
static pid_t fake_wait(pid_t pid, int *status, int options) {
    assert(pid == 42 && !options);
    waits++;
    if (scenario == 4 || (scenario == 7 && waits == 1)) {
        errno = scenario == 4 ? ECHILD : EINTR;
        return -1;
    }
    *status = scenario == 5 ? 256 : scenario == 6 ? SIGTERM : 0;
    return pid;
}
static int pclm10_upstream_psx(int argc, char **args) {
    assert(argc == 3 && !strcmp(args[0],"psx") && !strcmp(args[1],"-k"));
    assert(!strcmp(args[2],"MobileSafari") && !args[3]);
    terminations++;
    return 0;
}
#define getenv fake_getenv
#define signal fake_signal
#define posix_spawn fake_spawn
#define waitpid fake_wait
''' + text[first:last] + r'''
int main(void) {
    for (scenario = 0; scenario < 8; scenario++) {
        starts = waits = terminations = 0;
        pclm10_wifi_prepare_safari();
        assert(starts == (scenario != 0));
        assert(terminations == (scenario == 2 || scenario == 7));
    }
    return 0;
}
''')

    def test_angle_probe_checks_pixels_and_cleans_up_only_created_resources(self):
        production = (ROOT / "device/renoace/wifi/angle-probe.c").read_text()
        self.compile_and_run(r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
static int mode, destroyed_context, destroyed_surface, terminated, deleted;
static const char *program = "wland";
static const char *getprogname(void) { return program; }
static void setprogname(const char *name) { program = name; }
static void *platform(unsigned api, void *native, const int *a) {
    assert(api == 0x3202 && !native && a[0] == 0x3203 && a[1] == 0x3489);
    assert(!strcmp(program,"MobileSafari"));
    return mode == 3 ? 0 : (void *)1;
}
static unsigned initialize(void *d, int *major, int *minor) {
    assert(d == (void *)1); *major = 1; *minor = 5; return mode != 4;
}
static unsigned egl_error(void) { return 0x3000; }
static unsigned config(void *d, const int *a, void **c, int n, int *count) {
    assert(d == (void *)1 && a[0] == 0x3040 && n == 1);
    *c = (void *)2; *count = 1; return mode != 5;
}
static unsigned bind_api(unsigned api) { assert(api == 0x30a0); return 1; }
static void *context(void *d, void *c, void *shared, const int *a) {
    assert(d == (void *)1 && c == (void *)2 && !shared && a[1] == 2);
    return mode == 6 ? 0 : (void *)3;
}
static void *surface(void *d, void *c, const int *a) {
    assert(d == (void *)1 && c == (void *)2 && a[1] == 8 && a[3] == 8);
    return mode == 7 ? 0 : (void *)4;
}
static unsigned current(void *d, void *a, void *b, void *c) {
    assert(d == (void *)1);
    if (!a && !b && !c) return 1;
    assert(a == (void *)4 && b == a && c == (void *)3); return mode != 8;
}
static unsigned destroy_context(void *d, void *c) {
    assert(d == (void *)1 && c == (void *)3); destroyed_context++; return 1;
}
static unsigned destroy_surface(void *d, void *s) {
    assert(d == (void *)1 && s == (void *)4); destroyed_surface++; return 1;
}
static unsigned terminate(void *d) {
    assert(d == (void *)1); terminated++; return 1;
}
static const unsigned char *renderer(unsigned key) {
    assert(key == 0x1f01); return (const unsigned char *)"fixture renderer";
}
static unsigned gl_error(void) { return mode == 10 ? 0x502 : 0; }
static unsigned shader(unsigned type) { assert(type == 0x8b31); return mode == 11 ? 0 : 5; }
static void delete_shader(unsigned s) { assert(s == 5); deleted++; }
static void color(float r,float g,float b,float a) { assert(r == 0 && g == 1 && b == 0 && a == 1); }
static void clear(unsigned mask) { assert(mask == 0x4000); }
static void pixels(int x,int y,int w,int h,unsigned format,unsigned type,void *out) {
    assert(x == 3 && y == 3 && w == 1 && h == 1 && format == 0x1908 && type == 0x1401);
    const unsigned char good[4] = {0,255,0,255}, bad[4] = {0,0,0,0};
    memcpy(out,mode == 9 ? bad : good,4);
}
static void *fake_open(const char *name, int flags) {
    assert(!strcmp(program,"MobileSafari"));
    assert(strstr(name,"libANGLE-shared.dylib") && flags); return mode == 1 ? 0 : (void *)9;
}
static int fake_close(void *library) { assert(library == (void *)9); return 0; }
static void *fake_symbol(void *library, const char *key) {
    assert(library == (void *)9);
    if (mode == 2 && !strcmp(key,"EGL_Initialize")) return 0;
#define SYM(name, function) if (!strcmp(key,#name)) return (void *)function
    SYM(EGL_GetPlatformDisplayEXT,platform); SYM(EGL_Initialize,initialize);
    SYM(EGL_GetError,egl_error); SYM(EGL_ChooseConfig,config); SYM(EGL_BindAPI,bind_api);
    SYM(EGL_CreateContext,context); SYM(EGL_CreatePbufferSurface,surface);
    SYM(EGL_MakeCurrent,current); SYM(EGL_DestroyContext,destroy_context);
    SYM(EGL_DestroySurface,destroy_surface); SYM(EGL_Terminate,terminate);
    SYM(GL_GetString,renderer); SYM(GL_GetError,gl_error); SYM(GL_CreateShader,shader);
    SYM(GL_DeleteShader,delete_shader); SYM(GL_ClearColor,color); SYM(GL_Clear,clear);
    SYM(GL_ReadPixels,pixels);
#undef SYM
    assert(!strcmp(key,"EGL_DebugMessageControlKHR")); return 0;
}
#define dlopen fake_open
#define dlclose fake_close
#define dlsym fake_symbol
''' + production + r'''
int main(void) {
    for (mode = 0; mode < 12; mode++) {
        destroyed_context = destroyed_surface = terminated = deleted = 0;
        assert(pclm10_wifi_angle_probe() == (mode != 0));
        assert(!strcmp(program,"wland"));
        assert(terminated == (mode == 0 || mode >= 5));
        assert(destroyed_context == (mode == 0 || mode >= 7));
        assert(destroyed_surface == (mode == 0 || mode >= 8));
        assert(deleted == (mode == 0 || mode == 9 || mode == 10));
    }
    return 0;
}
''')

    def test_local_browser_probe_serves_fixed_page_and_accepts_only_known_events(self):
        production = (ROOT / "device/renoace/wifi/browser-probe.c").read_text()
        self.compile_and_run(r'''
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <arpa/inet.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>
static int checked_bind(int fd, const struct sockaddr *address, socklen_t length) {
    const struct sockaddr_in *v4 = (const void *)address;
    assert(length == sizeof(*v4) && v4->sin_family == AF_INET);
    assert(v4->sin_addr.s_addr == htonl(INADDR_LOOPBACK) && v4->sin_port == htons(47680));
    return bind(fd, address, length);
}
#define bind checked_bind
''' + production + r'''
#undef bind
static pid_t browser;
static void get(const char *path, const char *version, int status, int html) {
    int fd = socket(AF_INET, SOCK_STREAM, 0); assert(fd >= 0);
    struct sockaddr_in address = {0};
    address.sin_family = AF_INET; address.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    address.sin_port = htons(47680);
    assert(connect(fd, (void *)&address, sizeof(address)) == 0);
    char request[1400], reply[8192] = {0};
    int length = snprintf(request, sizeof(request), "GET %s %s\r\nHost: localhost\r\n\r\n", path, version);
    assert(length > 0 && (size_t)length < sizeof(request));
    assert(probe_send(fd, request, 7) == 0);
    assert(probe_send(fd, request + 7, (size_t)length - 7) == 0);
    size_t used = 0; ssize_t count;
    while ((count = read(fd, reply + used, sizeof(reply) - 1 - used)) > 0)
        used += (size_t)count;
    close(fd);
    char expected[32]; snprintf(expected, sizeof(expected), "HTTP/1.1 %d ", status);
    assert(!strncmp(reply, expected, strlen(expected)));
    if (html) {
        assert(strstr(reply, "PCLM10 browser probe"));
        assert(strstr(reply, "getImageData") && strstr(reply, "readPixels"));
        assert(strstr(reply, "requestAnimationFrame") && strstr(reply, "Cache-Control: no-store"));
    }
}
int pclm10_wifi_open_safari(void) {
    browser = fork(); assert(browser >= 0);
    if (!browser) {
        get("/", "HTTP/1.1", 200, 1);
        get("/step/js-start", "HTTP/1.1", 204, 0);
        get("/step/canvas-png-loaded", "HTTP/1.1", 204, 0);
        get("/step/canvas2d-promoted-ok", "HTTP/1.1", 204, 0);
        get("/step/canvas2d-promoted-untrusted", "HTTP/1.1", 404, 0);
        get("/step/canvas2d-scaled-ok", "HTTP/1.1", 204, 0);
        get("/step/webgl-texel-ok", "HTTP/1.1", 204, 0);
        get("/step/webgl-canvas-ok", "HTTP/1.1", 204, 0);
        get("/step/webgl-texture-untrusted", "HTTP/1.1", 404, 0);
        get("/step/untrusted", "HTTP/1.1", 404, 0);
        get("/step/webgl-ok", "HTTP/9.9", 404, 0);
        get("/step/raf-60?ms=1234", "HTTP/1.1", 204, 0);
        get("/step/raf-60?ms=1234x", "HTTP/1.1", 404, 0);
        get("/step/raf-60?ms=60001", "HTTP/1.1", 404, 0);
        get("/detail/webgl?m=vertex%3A%20failure", "HTTP/1.1", 204, 0);
        get("/detail/webgl?m=bad%0G", "HTTP/1.1", 404, 0);
        get("/detail/webgl?m=bad%", "HTTP/1.1", 404, 0);
        get("/detail/webgl?m=bad\x1b", "HTTP/1.1", 404, 0);
        get("/step/done", "HTTP/1.1", 204, 0);
        get("/", "HTTP/1.1", 200, 1); /* A preference change may reload the page. */
        for (unsigned i = 0; i < 44; i++) /* Keep the fixture within the 64-request cap. */
            get("/step/done", "HTTP/1.1", 204, 0);
        _exit(0);
    }
    return 0;
}
int main(void) {
    assert(pclm10_wifi_browser_probe() == 0);
    int status; assert(waitpid(browser, &status, 0) == browser);
    assert(WIFEXITED(status) && WEXITSTATUS(status) == 0);
    return 0;
}
''')
