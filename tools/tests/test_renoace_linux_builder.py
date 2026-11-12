import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "pclm10_linux_builder", ROOT / "device/renoace/kernel-builder/build.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class LinuxBuilderTests(unittest.TestCase):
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
