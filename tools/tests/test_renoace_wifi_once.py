from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


@unittest.skipUnless(shutil.which("cc"), "requires native C compiler")
class WifiOnceTests(unittest.TestCase):
    def test_latch_persists_and_failures_never_allow_retry(self):
        source = r'''
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static int fail_sync;
static int checked_sync(int fd) { return fail_sync ? -1 : fsync(fd); }
#define fsync checked_sync
#define PCLM10_WLAND_ONCE_DIR "."
''' + (ROOT / "device/renoace/wifi/bringup-once.c").read_text() + r'''
int main(void) {
    struct stat st;
    assert(pclm10_wifi_claim("") == -1);
    assert(pclm10_wifi_claim("../escape") == -1);
    assert(pclm10_wifi_claim("a/b") == -1);
    assert(pclm10_wifi_claim("123456789012345678901234567890123") == -1);
    assert(pclm10_wifi_claim("probe-01") == 1);
    assert(!stat("wland.once.probe-01", &st) && (st.st_mode & 0777) == 0600 && st.st_size == 2);
    assert(pclm10_wifi_claim("probe-01") == 0);
    fail_sync = 1;
    assert(pclm10_wifi_claim("failed") == -1);
    fail_sync = 0;
    assert(pclm10_wifi_claim("failed") == 0);
    assert(!symlink("missing-target", "wland.once.symlink"));
    assert(pclm10_wifi_claim("symlink") == 0);
    assert(access("missing-target", F_OK) == -1);
    assert(!mkdir("wland.once.directory", 0700));
    assert(pclm10_wifi_claim("directory") == 0);
    puts("WLAN persistent latch, invalid input and failed commit tests passed");
}
'''
        with tempfile.TemporaryDirectory(dir=ROOT / "out/community-pclm10") as temp:
            directory = Path(temp)
            test = directory / "once.c"
            test.write_text(source)
            executable = directory / "once-test"
            subprocess.run(["cc", "-std=c11", "-D_DEFAULT_SOURCE", "-O1", "-g",
                            "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                            str(test), "-o", str(executable)], check=True)
            subprocess.run([str(executable)], cwd=directory, check=True)


if __name__ == "__main__":
    unittest.main()
