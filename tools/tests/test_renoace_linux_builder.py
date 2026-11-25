import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "pclm10_linux_builder", ROOT / "device/renoace/kernel-builder/build.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class LinuxBuilderTests(unittest.TestCase):
    def test_rejects_installer_missing_optional_program_path_before_staging(self):
        current = (ROOT / "device/renoace/kernel-builder/pclm10_bootfiles.c").read_text()
        for name in ("wifi-policy125", "bluetool-bootstrap90", "autojoin-status56", "gpu-profiler95"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "pclm10_bootfiles.c").write_text(
                    current.replace('"bootfile,' + name + '"', '"stale-path"'))
                with mock.patch.object(builder, "__file__", str(root / "build.py")):
                    with self.assertRaisesRegex(ValueError, "optional program paths"):
                        builder.stage_bootfile_installer(root / "xnu")
                self.assertFalse((root / "xnu").exists())

    def test_rejects_installer_without_the_current_firmware_paths(self):
        current = (ROOT / "device/renoace/kernel-builder/pclm10_bootfiles.c").read_text()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "pclm10_bootfiles.c").write_text(
                current.replace('"bootfile,fw-modem.b24.part0"', '"stale-firmware-path"'))
            with mock.patch.object(builder, "__file__", str(root / "build.py")):
                with self.assertRaisesRegex(ValueError, "firmware"):
                    builder.stage_bootfile_installer(root / "xnu")
            self.assertFalse((root / "xnu").exists())

    def test_rejects_cached_installer_with_default_zlib_allocator_before_staging(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "pclm10_bootfiles.c"
            source.write_text("/* stale cached installer */\n"
                              "int status = uncompress(buffer, &size, input, length);\n")
            original = source.read_bytes()
            with mock.patch.object(builder, "__file__", str(root / "build.py")):
                with self.assertRaisesRegex(ValueError, "NO_ZCFUNCS"):
                    builder.stage_bootfile_installer(root / "xnu")
            self.assertFalse((root / "xnu").exists())
            self.assertEqual(source.read_bytes(), original)

    @unittest.skipUnless(os.environ.get("UNIXNU_TOOLCHAIN"), "requires the actual Linux XNU compiler")
    def test_runtime_release_store_does_not_use_lrcpc2(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, assembly = root / "release.c", root / "release.s"
            source.write_text("void store(unsigned long long *p, unsigned long long v) { "
                              "__atomic_store_n(p + 2, v, __ATOMIC_RELEASE); }\n")
            subprocess.run([str(Path(os.environ["UNIXNU_TOOLCHAIN"]) / "llvm/bin/clang"),
                            "-target", builder.KERNEL_TARGET, builder.KERNEL_CPU_FLAG,
                            "-Os", "-S", str(source), "-o", str(assembly)], check=True)
            text = assembly.read_text()
            self.assertIn("stlr", text)
            self.assertNotIn("stlur", text)

    def test_bootfile_installer_is_opt_in_and_staged_once(self):
        with tempfile.TemporaryDirectory() as directory:
            xnu = Path(directory)
            (xnu / "bsd/vfs").mkdir(parents=True)
            (xnu / "bsd/kern").mkdir(parents=True)
            vfs, init = xnu / "bsd/vfs/vfs_syscalls.c", xnu / "bsd/kern/bsd_init.c"
            vfs.write_text("/* original VFS */\n")
            init.write_text('\tbsd_init_kprintf("bsd_do_post - done");\n\n\tload_init_program(p);\n')
            builder.stage_bootfile_installer(xnu)
            first = vfs.read_bytes(), init.read_bytes()
            builder.stage_bootfile_installer(xnu)
            self.assertEqual((vfs.read_bytes(), init.read_bytes()), first)
            self.assertEqual(init.read_text().count("int install_error ="), 1)
            staged = (xnu / "bsd/vfs/pclm10_bootfiles.c").read_text()
            self.assertIn('PE_parse_boot_argn("pclm10-install"', staged)
            self.assertIn('O_EXCL | O_NOFOLLOW', staged)

    @unittest.skipUnless(os.environ.get("UNIXNU_TOOLCHAIN"), "requires the actual Linux XNU compiler")
    def test_kernel_destructors_use_xnu_sections_without_userland_atexit(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, obj = root / "destructor.cpp", root / "destructor.o"
            source.write_text('extern void external();\n'
                              'struct Global { Global() { external(); } ~Global() { external(); } };\n'
                              '__attribute__((always_destroy)) static Global value;\n')
            subprocess.run([str(Path(os.environ["UNIXNU_TOOLCHAIN"]) / "llvm/bin/clang"),
                            "-target", builder.KERNEL_TARGET, "-mcpu=cortex-a55+crypto",
                            "-mkernel", "-fapple-kext", "-fno-exceptions", "-fno-rtti",
                            "-fno-c++-static-destructors", *builder.KERNEL_DTOR_FLAGS,
                            "-c", str(source), "-o", str(obj)], check=True)
            symbols = subprocess.check_output(["xcrun", "nm", "-u", str(obj)], text=True)
            self.assertIn("external", symbols)
            self.assertNotIn("atexit", symbols)
            self.assertIn(b"__mod_term_func", obj.read_bytes())

    def test_kernel_runtime_uses_desktop_target_and_ignores_old_sdk_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            old = output / "fakeroot/usr/local/lib/kernel/libcc_kext.a"
            old.parent.mkdir(parents=True)
            old.write_bytes(b"old iOS library")
            helper = builder.load_linux_helper(output / "xnu", output)
            self.assertIn(builder.KERNEL_TARGET, helper.build_cc_kext.__code__.co_consts)
            self.assertIn(builder.KERNEL_CPU_FLAG, helper.build_cc_kext.__code__.co_consts)
            self.assertNotIn("arm64-apple-ios17.0", helper.build_cc_kext.__code__.co_consts)
            self.assertEqual(helper.HERE, builder.UNIXNU / "scripts/linux")
            self.assertEqual(helper.FAKEROOT, output / "fakeroot-macos")
            self.assertFalse((helper.FAKEROOT / "usr/local/lib/kernel/libcc_kext.a").exists())
            first = (output / "prepare-xnu-macos.py").read_bytes()
            builder.load_linux_helper(output / "xnu", output)
            self.assertEqual((output / "prepare-xnu-macos.py").read_bytes(), first)

    def test_hfs_target_copy_is_repeatable_and_preserves_the_sdk(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            sdk, xnu = root / "sdk", root / "xnu"
            source = sdk / "usr/include/TargetConditionals.h"
            source.parent.mkdir(parents=True)
            source.write_bytes((ROOT / "references/UniXNU-community/scripts/linux/TargetConditionals.h").read_bytes())
            original = source.read_bytes()
            hfs = xnu / "bsd/sweet_hfs"
            hfs.mkdir(parents=True)
            builder.stage_hfs_target(sdk, xnu)
            first = (hfs / "TargetConditionals.h").read_bytes()
            self.assertEqual(first, original)
            builder.stage_hfs_target(sdk, xnu)
            self.assertEqual((hfs / "TargetConditionals.h").read_bytes(), first)
            self.assertEqual(source.read_bytes(), original)
            toolchain = os.environ.get("UNIXNU_TOOLCHAIN")
            if toolchain:
                check = root / "hfs-target.c"
                check.write_text('#include "TargetConditionals.h"\n'
                                 '#if (TARGET_OS_IPHONE && !TARGET_OS_SIMULATOR)\n'
                                 '#error HFS would enable AppleKeyStore\n#endif\n'
                                 '#if !TARGET_OS_OSX || !TARGET_CPU_ARM64\n'
                                 '#error Incorrect desktop HFS or CPU policy\n#endif\n')
                subprocess.run([str(Path(toolchain) / "llvm/bin/clang"),
                                "-target", builder.KERNEL_TARGET, "-fsyntax-only",
                                "-I" + str(hfs), str(check)], check=True)

    def test_pointee_fix_preserves_the_compatibility_builtin(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            header = root / "osfmk/kern/kalloc.h"
            header.parent.mkdir(parents=True)
            header.write_text("#define KALLOC_TYPE_IS_COMPATIBLE_PTR(ptr, type) "
                              "(__builtin_xnu_types_compatible(__typeof__(*(ptr)), type) || "
                              "__builtin_xnu_types_compatible(__typeof__(*(ptr)), void))\n")
            builder.fix_pointee_check(root)
            fixed = header.read_text()
            self.assertEqual(fixed.count("__builtin_xnu_types_compatible"), 2)
            self.assertIn("__remove_pointer(__typeof__(ptr))", fixed)
            builder.fix_pointee_check(root)
            self.assertEqual(header.read_text(), fixed)
            toolchain = os.environ.get("UNIXNU_TOOLCHAIN")
            if toolchain:
                source = root / "pointee.cpp"
                source.write_text(fixed + "\n" + r'''
struct Data { unsigned long value; };
struct Pointer { void *value; };
static_assert(KALLOC_TYPE_IS_COMPATIBLE_PTR((void *)0, Data), "void wildcard");
static_assert(KALLOC_TYPE_IS_COMPATIBLE_PTR((Data *)0, Data), "same type");
static_assert(KALLOC_TYPE_IS_COMPATIBLE_PTR((const Data *)0, Data), "const pointee");
static_assert(!KALLOC_TYPE_IS_COMPATIBLE_PTR((Data *)0, Pointer), "reject wrong signature");
''')
                subprocess.run([str(Path(toolchain) / "llvm/bin/clang"), "-x", "c++",
                                "-std=gnu++14", "-target", "arm64-apple-ios16.0",
                                "-fsyntax-only", str(source)], check=True)

    def test_checkout_newlines_preserve_binary_and_edits(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            text, binary = root / "blacklist", root / "binary"
            text.write_bytes(b"line\n")
            binary.write_bytes(b"\0binary\r\n")
            subprocess.run(["git", "-C", str(root), "-c", "core.autocrlf=false", "add", "."], check=True)
            text.write_bytes(b"edited\r\n")
            builder.normalize_checkout(root)
            self.assertEqual(text.read_bytes(), b"edited\n")
            self.assertEqual(binary.read_bytes(), b"\0binary\r\n")

    def test_script_newlines_and_repeatability(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "validate.sh"
            script.write_bytes(b"#!/bin/bash\r\necho ok\r\n")
            source = root / "source.c"
            source.write_bytes(b"int x;\r\n")
            ignored = root / ".git"
            ignored.mkdir()
            (ignored / "hook.sh").write_bytes(b"private\r\n")
            builder.normalize_scripts(root)
            self.assertEqual(script.read_bytes(), b"#!/bin/bash\necho ok\n")
            builder.normalize_scripts(root)
            self.assertEqual(script.read_bytes(), b"#!/bin/bash\necho ok\n")
            self.assertEqual(source.read_bytes(), b"int x;\r\n")
            self.assertEqual((ignored / "hook.sh").read_bytes(), b"private\r\n")

    def test_source_rewrite_is_repeatable_and_rejects_ambiguous_input(self):
        parent = ROOT / "out/community-pclm10"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as directory:
            path = Path(directory) / "source.sh"
            path.write_bytes(b"before\r\nold\r\nafter\r\n")
            builder.replace_once(path, "old", "fixed")
            first = path.read_bytes()
            self.assertEqual(first.count(b"fixed"), 1)
            builder.replace_once(path, "old", "fixed")
            self.assertEqual(path.read_bytes(), first)
            for text in ("unrelated", "old old", "old fixed", "fixed fixed"):
                path.write_text(text)
                with self.assertRaises(ValueError):
                    builder.replace_once(path, "old", "fixed")
                self.assertEqual(path.read_text(), text)


if __name__ == "__main__":
    unittest.main()
