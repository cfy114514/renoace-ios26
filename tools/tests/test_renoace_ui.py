"""Run the production USB input parser/state and session checks under sanitizers."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
import sys

ROOT = Path(__file__).resolve().parents[2]
USB = ROOT / "out/community-pclm10/xnu-gpu/pexpert/qcom_usb_debug/kernel"


class PhoneInputTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc") and (USB / "QcomUsbScreenshot.c").is_file(),
                         "requires native C and prepared screenshot source")
    def test_framebuffer_stride_transition(self):
        source = r'''
#include <assert.h>
#include <string.h>
#include "QcomUsbScreenshot.c"
int main(void) {
    uint8_t fb[32], rgb[18];
    uint32_t w=0,h=0;
    memset(fb,0xcc,sizeof(fb));
    assert(!qcom_usb_debug_framebuffer_stride(16));
    struct qcom_usb_framebuffer descriptor={fb,sizeof(fb),3,2,12,QCOM_USB_BGRA8888};
    assert(qcom_usb_debug_register_framebuffer(&descriptor));
    for(unsigned y=0;y<2;y++) for(unsigned x=0;x<3;x++) {
        fb[y*12+x*4]=1; fb[y*12+x*4+1]=2; fb[y*12+x*4+2]=3;
    }
    assert(copy_fixed(&fixed,rgb,sizeof(rgb),&w,&h) && w==3 && h==2);
    assert(rgb[9]==3 && rgb[10]==2 && rgb[11]==1);
    assert(!qcom_usb_debug_framebuffer_stride(11));
    assert(!qcom_usb_debug_framebuffer_stride(17));
    assert(!qcom_usb_debug_framebuffer_stride(UINT32_MAX));
    assert(__atomic_load_n(&fixed_stride,__ATOMIC_ACQUIRE)==12);
    memset(fb,0xcc,sizeof(fb));
    for(unsigned y=0;y<2;y++) for(unsigned x=0;x<3;x++) {
        fb[y*16+x*4]=(uint8_t)(10+y); fb[y*16+x*4+1]=20; fb[y*16+x*4+2]=30;
    }
    assert(qcom_usb_debug_framebuffer_stride(16));
    assert(!copy_fixed(&fixed,rgb,sizeof(rgb)-1,&w,&h));
    assert(copy_fixed(&fixed,rgb,sizeof(rgb),&w,&h) && h==2);
    for(unsigned p=0;p<6;p++) {
        assert(rgb[p*3]==30 && rgb[p*3+1]==20 && rgb[p*3+2]==10+p/3);
    }
    assert(qcom_usb_shot_capture(42)==1);
    struct qcom_usb_screenshot_info info;
    assert(qcom_usb_shot_info(&info) && info.width==3 && info.height==2);
    assert(info.crc32==sxnu_control_crc32(rgb,sizeof(rgb)));
    assert(!qcom_usb_debug_register_framebuffer(&descriptor));
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "test.c").write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", "-I" + str(USB),
                            str(path / "test.c"), "-o", str(path / "test")], check=True)
            subprocess.run([str(path / "test")], check=True)

    def test_host_input_encoding(self):
        sys.path.insert(0, str(ROOT / "tools"))
        from renoace_phone_ui import encode_input, control
        for verb, values in (("TOUCH", (1, 1079, 2399)), ("HOME", (0,))):
            frame = encode_input(verb, values, 0x123456789abcdef0, 1)
            body, crc = frame.rstrip(b"\n").rsplit(b" ", 1)
            self.assertEqual(int(crc, 16), control.crc32(body))
            self.assertLessEqual(len(frame), 128)
        for values in ((1, 1080, 0), (1, 0, 2400), (True, 0, 0),
                       (2, 0, 0), (1, -1, 0), (1, 0), (1, 0.1, 0)):
            with self.assertRaises(ValueError):
                encode_input("TOUCH", values, 1, 1)
        with self.assertRaises(control.ControlError):
            encode_input("HOME", (1,), 0, 0)

    @unittest.skipUnless(shutil.which("cc") and (USB / "QcomUsbInput.h").is_file(),
                         "requires native C and prepared UI source")
    def test_parser_session_bounds_and_stuck_input_release(self):
        source = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "QcomUsbControl.h"
static unsigned touches, keys;
static int touchDown, homeDown;
void sweet_hid_touch(int finger, int down, int x, int y) {
    assert(finger==9 && x>=0 && x<1080 && y>=0 && y<2400);
    touches++; touchDown=down;
}
void sweet_hid_key(int key,int down) { assert(key==3); keys++; homeDown=down; }
int sweet_hid_ready(void) { return 1; }
static int parse(const char *command, struct sxnu_control_frame *frame) {
    char line[128];
    int n=snprintf(line,sizeof(line),"SXNU1 123456789abcdef0 00000001 %s",command);
    assert(n>0 && n<115);
    uint32_t crc=sxnu_control_crc32(line,(size_t)n);
    n+=snprintf(line+n,sizeof(line)-(size_t)n," %08x",crc);
    return sxnu_control_parse(line,(size_t)n,frame);
}
int main(void) {
    struct sxnu_control_frame f={0};
    struct sxnu_control_state session={0};
    struct sxnu_input_state state={0};
    assert(parse("TOUCH 1,1079,2399",&f));
    assert(f.input.down==1 && f.input.x==1079 && f.input.y==2399);
    sxnu_control_state_reset(&session,0x123456789abcdef0ULL,1);
    assert(sxnu_control_accept(&session,&f)==SXNU_CONTROL_VERB_TOUCH);
    f.session++; assert(sxnu_control_accept(&session,&f)==SXNU_CONTROL_VERB_INVALID);
    f.session--; assert(sxnu_control_commit(&session,&f,SXNU_CONTROL_VERB_TOUCH));
    assert(sxnu_control_accept(&session,&f)==SXNU_CONTROL_VERB_INVALID); /* replay */
    sxnu_input_apply(&state,&f.input,100,200);
    assert(touches==1 && touchDown && state.deadline==300);
    sxnu_input_expire(&state,299); assert(touchDown);
    sxnu_input_expire(&state,300); assert(!touchDown && touches==2);
    sxnu_input_expire(&state,301); assert(touches==2);
    assert(parse("HOME 1",&f));
    sxnu_input_apply(&state,&f.input,100,200); assert(keys==1 && homeDown);
    assert(parse("TOUCH 1,0000,0000",&f));
    sxnu_input_apply(&state,&f.input,110,200);
    sxnu_input_release(&state);
    assert(!touchDown && !homeDown && keys==2 && touches==4);
    assert(parse("HOME 0",&f) && !f.input.down && f.input.home);
    assert(parse("PING",&f) && f.verb==SXNU_CONTROL_VERB_PING);
    assert(parse("SCREENSHOT",&f));
    const char *bad[]={"TOUCH","TOUCH 1,1080,2399","TOUCH 1,1079,2400",
        "TOUCH 2,0540,1200","TOUCH 1,-001,1200","TOUCH 1,10000,1200",
        "TOUCH 1,0000,0000 extra","TOUCH 1,0a00,0000","TOUCH  1,0000,0000",
        "HOME 2","HOME 01","HOME -1","HOME 1 extra","PING 0","POWER 1"};
    for(unsigned i=0;i<sizeof(bad)/sizeof(bad[0]);i++) assert(!parse(bad[i],&f));
    uint8_t payload[11]="1,1079,2399";
    for(size_t n=0;n<11;n++) assert(!sxnu_input_parse(payload,n,0,&f.input));
    for(unsigned x=0;x<256;x++) {
        payload[2]=(uint8_t)x;
        int valid=x>='0' && x<='1';
        assert(sxnu_input_parse(payload,11,0,&f.input)==valid);
    }
}
'''
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            (path / "test.c").write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=address,undefined", "-I" + str(USB),
                            str(path / "test.c"), "-o", str(path / "test")], check=True)
            subprocess.run([str(path / "test")], check=True)


if __name__ == "__main__":
    unittest.main()
