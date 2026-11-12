#!/usr/bin/env python3
"""Build an already prepared PCLM10 XNU 8796 tree inside the Linux toolchain image."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
UNIXNU = ROOT / "references/UniXNU-community"
UNIXNU_PIN = "95ad78129203442c3c14c02336303adbddf8d0a3"
SDK_PIN = "0222fd5413cf4b9af096f37b4621afa2688572f7"
DEPS = {
    "AvailabilityVersions": "f3b52ca75ee842a8ac593bd7b03f9f4768c15755",
    "libplatform": "c7b97b198e8329813fd9ca7fe122a82c2cffc109",
    "libdispatch": "cdb61e93e803d0093635f356753a9a30c09836db",
    "Libc": "a61a5933206342413af76579500f313a045c1c33",
}


def run(*args, **kwargs):
    return subprocess.run([str(arg) for arg in args], check=True, **kwargs)


def head(path):
    return subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()


def fetch(path, name, pin):
    if not path.exists():
        run("git", "init", "-q", path)
        run("git", "-C", path, "fetch", "-q", "--depth", "1",
            "https://github.com/apple-oss-distributions/" + name, pin)
        run("git", "-C", path, "switch", "--detach", "-q", "FETCH_HEAD")
    if head(path) != pin:
        raise ValueError(f"unexpected dependency revision: {path}")


def replace_once(path, old, new):
    text = path.read_text()
    if text.count(new) == 1 and old not in text:
        return
    if text.count(old) != 1 or new in text:
        raise ValueError(f"source anchor mismatch in {path}: {old!r}")
    path.write_text(text.replace(old, new, 1))


def normalize_scripts(root):
    for directory, children, files in os.walk(root):
        children[:] = [name for name in children if name != ".git"]
        for name in files:
            path = Path(directory) / name
            if path.suffix not in (".sh", ".py", ".pl", ".awk", ".rb"):
                continue
            data = path.read_bytes()
            if b"\r\n" in data:
                path.write_bytes(data.replace(b"\r\n", b"\n"))
            if data.startswith(b"#!"):
                path.chmod(path.stat().st_mode | 0o100)


def normalize_checkout(root):
    entries = subprocess.check_output(["git", "-C", str(root), "ls-files", "--eol", "-z"], text=True)
    for entry in entries.split("\0"):
        if not entry:
            continue
        attributes, name = entry.split("\t", 1)
        fields = attributes.split()
        if fields[0] == "i/lf" and fields[1] in ("w/crlf", "w/mixed"):
            path = root / name
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))


def fix_pointee_check(xnu):
    path = xnu / "osfmk/kern/kalloc.h"
    text = path.read_text()
    if "#define KALLOC_POINTEE_TYPE(ptr)" in text:
        return
    anchor = "#define KALLOC_TYPE_IS_COMPATIBLE_PTR(ptr, type)"
    if text.count(anchor) != 1 or text.count("__typeof__(*(ptr))") != 2:
        raise ValueError("unexpected kalloc pointer compatibility macro")
    # Clang 24 rejects even unevaluated void dereferences in C++; keep the same pointee type.
    helper = ("#if defined(__cplusplus)\n"
              "#define KALLOC_POINTEE_TYPE(ptr) __remove_pointer(__typeof__(ptr))\n"
              "#else\n#define KALLOC_POINTEE_TYPE(ptr) __typeof__(*(ptr))\n#endif\n")
    path.write_text(text.replace("__typeof__(*(ptr))", "KALLOC_POINTEE_TYPE(ptr)")
                    .replace(anchor, helper + anchor))


def load_linux_helper(xnu, output):
    if head(UNIXNU) != UNIXNU_PIN:
        raise ValueError("unexpected UniXNU Linux toolchain revision")
    path = UNIXNU / "scripts/linux/prepare-xnu.py"
    spec = importlib.util.spec_from_file_location("unixnu_linux_prepare", path)
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    helper.ROOT, helper.XNU, helper.FAKEROOT = output, xnu, output / "fakeroot"
    helper.LIBC_COMMIT = DEPS["Libc"]
    return helper


def prepare(xnu, output, ios_sdk):
    if head(xnu) != "1b191cb58250d0705d8a51287127505aa4bc0789":
        raise ValueError("expected XNU 8796.141.3")
    normalize_checkout(xnu)
    fix_pointee_check(xnu)
    for relative, marker in (
        ("bsd/dev/sweet_gpu.c", "PCLM10 GPU SELFTEST: BLIT PASS"),
        ("bsd/dev/sweet_gpu.c", "0x180000000ULL"),
        ("bsd/dev/sweet_pmem.c", "atop_64(0xffffffffULL)"),
    ):
        if marker not in (xnu / relative).read_text():
            raise ValueError(f"PCLM10 source preparation missing: {relative}: {marker}")
    output.mkdir(parents=True, exist_ok=True)
    deps = output / "sources"
    deps.mkdir(exist_ok=True)
    for name, pin in DEPS.items():
        fetch(deps / name, name, pin)
    replace_once(deps / "AvailabilityVersions/Makefile",
                 "ln -s ../../../../../../../usr/include/AvailabilityVersions.h",
                 "ln -sf ../../../../../../../usr/include/AvailabilityVersions.h")
    helper = load_linux_helper(xnu, output)
    helper.rewrite_sources()
    sdk = helper.FAKEROOT
    if ios_sdk.name != "iPhoneOS16.5.sdk" or head(ios_sdk.parent) != SDK_PIN:
        raise ValueError("unexpected iOS SDK revision")
    for name in ("Availability.h", "AvailabilityInternal.h", "AvailabilityMacros.h"):
        shutil.copyfile(ios_sdk / "usr/include" / name, sdk / "usr/include" / name)
    os.environ.update(UNIXNU_SDKROOT=str(sdk), UNIXNU_SDK_VERSION="16.7",
                      UNIXNU_SDK_BUILD="20H392", GIT_TERMINAL_PROMPT="0")
    os.environ.update(MACHINE_CONFIG="SWEET", MACOS_VERSION="13.5")
    # The same providers as the known booting kernel; do not substitute empty stubs.
    for number, target in (("0019", "bsd/pthread/sweet_libpthread"),
                           ("0020", "libkern/crypto/sweet_bearssl")):
        if not (xnu / target).is_dir():
            script, = (ROOT / "references/ios-sweet/xnu/patches").glob(number + "-*.sh")
            run("bash", cwd=xnu, input=script.read_text(), text=True)
    normalize_scripts(xnu)
    shutil.copyfile(sdk / "usr/include/TargetConditionals.h",
                    xnu / "bsd/sweet_hfs/TargetConditionals.h")
    # Linux has no Apple SDK. All SDK paths point at the installed open-source headers.
    replace_once(xnu / "bsd/sys/make_symbol_aliasing.sh",
                 'AVAILABILITY_PL="${SDKROOT}/${DRIVERKITROOT}/usr/local/libexec/availability.pl"',
                 'AVAILABILITY_PL="${SDKROOT}/usr/local/libexec/availability.pl"')
    for directory in ("include", "private"):
        shutil.copytree(deps / "libplatform" / directory, sdk / "usr/local/include", dirs_exist_ok=True)
    shutil.copytree(deps / "libplatform/private/platform",
                    sdk / "System/Library/Frameworks/Kernel.framework/Versions/A/PrivateHeaders/platform",
                    dirs_exist_ok=True)
    headers = sdk / "usr/local/include/os"
    headers.mkdir(parents=True, exist_ok=True)
    for header in (deps / "libdispatch/os").glob("*.h"):
        result = subprocess.run(["unifdef", "-DKERNEL=1", "-DOS_FIREHOSE_SPI=1",
                                 "-DOS_VOUCHER_ACTIVITY_SPI_TYPES=1", "-UOS_VOUCHER_ACTIVITY_SPI", str(header)],
                                capture_output=True)
        if result.returncode not in (0, 1):
            raise RuntimeError(result.stderr.decode())
        (headers / header.name).write_bytes(result.stdout)
    inputs = {"xnu": head(xnu), "linux_toolchain": UNIXNU_PIN, "availability_sdk": SDK_PIN, **DEPS}
    inputs["drivers"] = {name: hashlib.sha256((xnu / name).read_bytes()).hexdigest()
                         for name in ("bsd/dev/sweet_gpu.c", "bsd/dev/sweet_a6xx.c",
                                      "bsd/dev/sweet_pmem.c", "bsd/dev/flame_wlan.c")}
    (output / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n")
    return helper


def build(xnu, output, helper, jobs):
    sdk = helper.FAKEROOT
    toolchain = Path(os.environ["UNIXNU_TOOLCHAIN"])
    os.environ.update(PLATFORM="iPhoneOS", HOST_CC=str(toolchain / "CommandLineTools/usr/bin/xnu-host-cc"),
                      MIGCOM=str(toolchain / "CommandLineTools/usr/libexec/migcom"))
    run("make", "-C", output / "sources/AvailabilityVersions", "install",
        "OBJROOT=" + str(output / "availability"), "SYMROOT=" + str(output / "availability"),
        "DSTROOT=" + str(sdk))
    args = ["SDKROOT=iphoneos", "ARCH_CONFIGS=ARM64", "MACHINE_CONFIGS=SWEET", "KERNEL_CONFIGS=DEVELOPMENT",
            "ARCH_STRING_FOR_CURRENT_MACHINE_CONFIG=arm64", "RC_DARWIN_KERNEL_VERSION=22.6.0",
            "RC_ProjectSourceVersion=8796.141.3", "BUILD_LTO=0", "BUILD_WERROR=0", "BUILD_DSYM=0",
            "TIGHTBEAMC=tightbeamc-not-supported", f"MAKEJOBS=-j{jobs}",
            f"MEMORY_SIZE={os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')}",
            f"SYSCTL_HW_PHYSICALCPU={os.cpu_count()}", f"SYSCTL_HW_LOGICALCPU={os.cpu_count()}",
            "OBJROOT=" + str(output / "obj"), "SYMROOT=" + str(output / "sym"), "DSTROOT=" + str(sdk),
            "FAKEROOT_DIR=" + str(sdk)]
    run("make", "-C", xnu, "installhdrs", *args)
    helper.build_cc_kext()
    dispatch = output / "sources/libdispatch"
    libdir = sdk / "usr/local/lib/kernel"
    libdir.mkdir(parents=True, exist_ok=True)
    obj = output / "firehose_buffer.o"
    run("xcrun", "clang", "-target", "arm64-apple-ios16.0", "-std=gnu11", "-Os", "-g",
        "-mkernel", "-nostdinc", "-Wno-packed", "-DKERNEL=1", "-DDISPATCH_USE_DTRACE=0",
        "-DOS_ATOMIC_CONFIG_MEMORY_ORDER_DEPENDENCY=1", "-DOS_ATOMIC_CONFIG_STARVATION_FREE_ONLY=0",
        *["-I" + str(path) for path in (dispatch,
          sdk / "System/Library/Frameworks/Kernel.framework/PrivateHeaders",
          sdk / "System/Library/Frameworks/Kernel.framework/Headers", sdk / "usr/include",
          sdk / "usr/local/include", sdk / "usr/local/include/os",
          sdk / "usr/local/include/firehose", xnu / "EXTERNAL_HEADERS")],
        "-c", dispatch / "src/firehose/firehose_buffer.c", "-o", obj)
    run("xcrun", "libtool", "-static", "-o", libdir / "libfirehose_kernel.a", obj)
    private = sdk / "usr/local/include/kernel/os/firehose_buffer_private.h"
    private.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(sdk / "usr/local/include/os/firehose_buffer_private.h", private)
    run("make", "-C", xnu, "install", *args, "LD_KERNEL_LIBS=" + str(libdir / "libcc_kext.a"))
    kernel = sdk / "System/Library/Kernels/kernel.development.sweet"
    if not kernel.is_file() or kernel.stat().st_size < 1024 * 1024:
        raise RuntimeError("build did not produce a kernel")
    (output / "SHA256SUMS").write_text(hashlib.sha256(kernel.read_bytes()).hexdigest() + "  " + str(kernel) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xnu", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--out", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--ios-sdk", type=lambda p: Path(p).resolve(), required=True)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    helper = prepare(args.xnu, args.out, args.ios_sdk)
    if not args.prepare_only:
        build(args.xnu, args.out, helper, args.jobs)


if __name__ == "__main__":
    main()
