import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_bluetooth import prepare


@unittest.skipUnless((ROOT / "references/QcaBluetooth/out/linux/btqca.c").is_file(),
                     "pinned QcaBluetooth/Linux inputs are not staged")
class RenoAceBtProtocolTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(dir=ROOT / "out/community-pclm10")
        self.addCleanup(self.directory.cleanup)
        self.output = Path(self.directory.name) / "qbt"
        self.source = ROOT / "references/QcaBluetooth"
        self.manifest = prepare(self.source, self.output)

    def test_locked_linux_code_is_preserved(self):
        for name, digest in self.manifest["linux_files"].items():
            self.assertEqual(hashlib.sha256((self.output / "linux" / Path(name).name).read_bytes()).hexdigest(), digest)
        adapter = (self.output / "src/qbt_linux.c").read_text()
        self.assertNotIn("QCA_WCN7850", adapter)
        self.assertIn("QCA_WCN3990", adapter)
        self.assertNotIn("qca_send_pre_shutdown_cmd(&h)", adapter)
        self.assertFalse(self.manifest["hardware_verified"])
        with self.assertRaises(FileExistsError):
            prepare(self.source, self.output)

    @unittest.skipUnless(shutil.which("cc"), "requires a native C compiler and sanitizers")
    def test_wcn3990_vendor_events_firmware_and_failure_paths(self):
        # Reuse the pinned upstream H4 controller model with WCN3990's documented wire format.
        fixture = (self.source / "tests/runtime.c").read_text()

        def change(old, new):
            nonlocal fixture
            self.assertEqual(fixture.count(old), 1)
            fixture = fixture.replace(old, new, 1)

        change("if(f->missing_replies)return;",
               "if(f->missing_replies)return;\n"
               "    if(op==0xfc00){uint8_t e[260]={4,0xff,(uint8_t)n};"
               "memcpy(e+3,p,n);queue(f,e,n+3,200000);return;}")
        change("length=15;response[2]=0;put32(response+3,0x21);put16(response+7,0x1234);"
               "put16(response+9,0x0200);put32(response+11,0x400c0200);",
               "length=14;response[1]=2;put32(response+2,0x21);put16(response+6,0x1234);"
               "put16(response+8,0x0201);put32(response+10,0x40010200);")
        change("unsigned bytes=param[1];",
               "response[1]=4;response[2]=f->progress_loss?1:0;length=3;unsigned bytes=param[1];")
        change("tag[13]==17", "tag[14]==0")
        change('if(!strcmp(name,"qca/hmtbtfw20.tlv"))',
               'if(f->board_specific)return -ENOENT;\n    if(!strcmp(name,"qca/crbtfw21.tlv"))')
        change('if(!strcmp(name,"qca/hmtnv20.bin"))', 'if(!strcmp(name,"qca/crnv21.bin"))')
        change('assert(!strcmp(name,"qca/hmtnv20.b1234"));return -ENOENT;',
               'assert(!"unexpected firmware family");return -ENOENT;')
        change("return qbt_boot(f->q,3200000,address)", "return qbt_boot(f->q,115200,address)")
        fixture = fixture[:fixture.index("static void initialization(void)")] + r'''
int main(void) {
    for (unsigned mode=0; mode<=3; mode+=3) {
        struct fixture *f=calloc(1,sizeof(*f)); make(f,mode);
        assert(!boot(f)); struct qbt_info info; qbt_get_info(f->q,&info);
        assert(info.state==2 && info.baud==115200 && info.rom==0x0201);
        assert(info.product==0x21 && info.soc==0x40010200);
        assert(f->firmware_gets==2 && f->nvm_edited && f->address_written);
        assert(!f->speed && !f->flow_off && !f->flow_on);
        unsigned commands=f->commands; assert(!qbt_shutdown(f->q));
        assert(f->commands==commands);
        destroy(f); free(f);
    }
    for (unsigned failure=0;failure<4;failure++) {
        struct fixture *f=calloc(1,sizeof(*f)); make(f,0);
        f->missing_replies=failure==0; f->board_specific=failure==1;
        f->failed_opcode=failure==2?0x0c03:0;
        f->progress_loss=failure==3;
        int expected=failure==0?-ETIMEDOUT:failure==1?-ENOENT:-EIO;
        assert(boot(f)==expected);
        struct qbt_info info; qbt_get_info(f->q,&info);
        assert(info.state==3 && info.error==expected);
        destroy(f); free(f);
    }
    puts("PASS: simulated WCN3990 vendor events, CR firmware, NVM, address and errors");
    return 0;
}
'''
        test = self.output / "wcn3990-test.c"
        executable = self.output / "wcn3990-test"
        test.write_text(fixture)
        subprocess.run([
            "cc", "-std=c11", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
            "-Wno-unused-parameter", "-Wno-sign-compare", "-Wno-unused-function",
            "-Wno-misleading-indentation",
            "-fsanitize=address,undefined",
            *["-I" + str(self.output / p) for p in ("include", "src", "shim", "linux")],
            str(self.output / "src/qbt_core.c"), str(self.output / "src/qbt_linux.c"),
            str(self.output / "linux/btqca.c"), str(test), "-o", str(executable)
        ], check=True)
        subprocess.run([str(executable)], check=True)


if __name__ == "__main__":
    unittest.main()
