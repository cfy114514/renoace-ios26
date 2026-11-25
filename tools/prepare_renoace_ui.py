#!/usr/bin/env python3
"""Add opt-in, session-bound phone touch/Home commands to the existing USB worker."""
import argparse
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
USB = Path("pexpert/qcom_usb_debug/kernel")
HID = Path("iokit/Kernel/arm/hid/SweetHID.cpp")


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError("UI preparation source mismatch: " + old[:80])
    return text.replace(old, new)


def prepare_screenshot_stride(xnu):
    public = xnu / "pexpert/qcom_usb_debug/include/QcomUsbScreenshot.h"
    capture = xnu / USB / "QcomUsbScreenshot.c"
    framebuffer = xnu / "iokit/Kernel/arm/SweetFramebuffer.cpp"
    h, c, cpp = public.read_text(), capture.read_text(), framebuffer.read_text()
    h = replace(h, "#ifdef __cplusplus\n}\n",
                "/* Update only the row pitch inside the originally registered mapping. */\n"
                "int qcom_usb_debug_framebuffer_stride(uint32_t stride);\n"
                "#ifdef __cplusplus\n}\n")
    c = replace(c, "static struct qcom_usb_framebuffer fixed;",
                "static struct qcom_usb_framebuffer fixed;\nstatic uint32_t fixed_stride;")
    c = replace(c, "    const struct qcom_usb_framebuffer *fb = cookie;",
                "    const struct qcom_usb_framebuffer *fb = cookie;\n"
                "    uint32_t stride = __atomic_load_n(&fixed_stride, __ATOMIC_ACQUIRE);")
    c = replace(c, "fb->pixels + (size_t)y * fb->stride", "fb->pixels + (size_t)y * stride")
    c = replace(c, "    *width = fb->width; *height = fb->height;",
                "    if (stride != __atomic_load_n(&fixed_stride, __ATOMIC_ACQUIRE)) return 0;\n"
                "    *width = fb->width; *height = fb->height;")
    c = replace(c, "    fixed = *fb; provider = copy_fixed; provider_cookie = &fixed;",
                "    fixed = *fb; provider = copy_fixed; provider_cookie = &fixed;\n"
                "    __atomic_store_n(&fixed_stride, fb->stride, __ATOMIC_RELAXED);")
    c = replace(c, "static uint32_t run_length(uint32_t at)",
                """int qcom_usb_debug_framebuffer_stride(uint32_t stride)
{
    if (__atomic_load_n(&provider_state, __ATOMIC_ACQUIRE) != 2u ||
        provider != copy_fixed || stride < (uint64_t)fixed.width * 4u ||
        (uint64_t)stride * fixed.height > fixed.bytes) return 0;
    __atomic_store_n(&fixed_stride, stride, __ATOMIC_RELEASE);
    return 1;
}
static uint32_t run_length(uint32_t at)""")
    cpp = replace(cpp, "qud_fb.bytes = (size_t)fHeight * fRowBytes;",
                  "qud_fb.bytes = (size_t)fHeight * mapRowBytes;")
    cpp = replace(cpp, "\t\tfRowBytes = SWEET_FB_GPU_ROWBYTES;",
                  "\t\tfRowBytes = SWEET_FB_GPU_ROWBYTES;\n"
                  "\t\tIOLog(\"SWEET FB: usb screenshot stride=%u updated=%d\\n\", fRowBytes,\n"
                  "\t\t    qcom_usb_debug_framebuffer_stride(fRowBytes));")
    public.write_text(h)
    capture.write_text(c)
    framebuffer.write_text(cpp)


def prepare(xnu):
    protocol = xnu / USB / "QcomUsbControl.h"
    worker = xnu / USB / "QcomXnuUsbDebug.c"
    hid = xnu / HID
    h, c, cpp = protocol.read_text(), worker.read_text(), hid.read_text()
    h = replace(h, "#include <stdint.h>", '#include <stdint.h>\n#include "QcomUsbInput.h"')
    h = replace(h, "    SXNU_CONTROL_VERB_SHOTNEXT\n", "    SXNU_CONTROL_VERB_SHOTNEXT,\n"
                "    SXNU_CONTROL_VERB_TOUCH,\n    SXNU_CONTROL_VERB_HOME\n")
    h = replace(h, "    enum sxnu_control_verb verb;\n};",
                "    enum sxnu_control_verb verb;\n    struct sxnu_input_event input;\n};")
    h = replace(h, "    return SXNU_CONTROL_VERB_INVALID;\n}\n\nstatic inline const char *",
                """    if (bytes == 5u && text[0] == 'T' && text[1] == 'O' &&
        text[2] == 'U' && text[3] == 'C' && text[4] == 'H') return SXNU_CONTROL_VERB_TOUCH;
    if (bytes == 4u && text[0] == 'H' && text[1] == 'O' &&
        text[2] == 'M' && text[3] == 'E') return SXNU_CONTROL_VERB_HOME;
    return SXNU_CONTROL_VERB_INVALID;
}

static inline const char *""")
    h = replace(h, '    case SXNU_CONTROL_VERB_SHOTNEXT: return "SHOTNEXT";',
                '    case SXNU_CONTROL_VERB_SHOTNEXT: return "SHOTNEXT";\n'
                '    case SXNU_CONTROL_VERB_TOUCH: return "TOUCH";\n'
                '    case SXNU_CONTROL_VERB_HOME: return "HOME";')
    h = replace(h, "    crc_start = cursor;", """    frame->input = (struct sxnu_input_event){0};
    if (verb == SXNU_CONTROL_VERB_TOUCH || verb == SXNU_CONTROL_VERB_HOME) {
        size_t start = cursor;
        while (cursor < bytes && p[cursor] != (uint8_t)' ') cursor++;
        if (cursor >= bytes || !sxnu_input_parse(p + start, cursor - start,
                verb == SXNU_CONTROL_VERB_HOME, &frame->input)) return 0;
        cursor++;
    }
    crc_start = cursor;""")
    assert h.count("> SXNU_CONTROL_VERB_SHOTNEXT") == 2
    h = h.replace("> SXNU_CONTROL_VERB_SHOTNEXT", "> SXNU_CONTROL_VERB_HOME")
    h = replace(h, " * CRC-32/IEEE covers", " * TOUCH requires d,xxxx,yyyy; HOME requires d before CRC. Other verbs have no payload.\n"
                " * CRC-32/IEEE covers")
    c = replace(c, "static volatile uint64_t control_reboot_session;",
                "static volatile uint64_t control_reboot_session;\n"
                "static struct sxnu_input_state control_input;\nstatic int control_input_enabled;")
    c = replace(c, "static void control_rotate_session_owned(void)\n{",
                "static void control_rotate_session_owned(void)\n{\n"
                "    sxnu_input_release(&control_input);")
    c = replace(c, "    int reboot_accepted = 0;", "    int reboot_accepted = 0;\n    int input_accepted = 0;")
    c = replace(c, "    case SXNU_CONTROL_VERB_REBOOT:\n",
                """    case SXNU_CONTROL_VERB_TOUCH:
    case SXNU_CONTROL_VERB_HOME:
        input_accepted = control_input_enabled && sweet_hid_ready() &&
            !__atomic_load_n(&control_reboot_requested, __ATOMIC_ACQUIRE);
        reply_bytes = control_reply_reboot(reply, sizeof(reply), frame,
            input_accepted ? "OK" : "ERR", input_accepted ? "queued" : "unavailable");
        break;
    case SXNU_CONTROL_VERB_REBOOT:
""")
    c = replace(c, "    if (shot_bytes) (void)qcom_usb_shot_commit(shot_bytes);",
                """    if (input_accepted)
        sxnu_input_apply(&control_input, &frame->input, counter(),
                         status->counter_frequency * 2u);
    if (shot_bytes) (void)qcom_usb_shot_commit(shot_bytes);""")
    c = replace(c, "    if (accepted == SXNU_CONTROL_VERB_REBOOT && reboot_accepted) {",
                "    if (accepted == SXNU_CONTROL_VERB_REBOOT && reboot_accepted) {\n"
                "        sxnu_input_release(&control_input);")
    c = replace(c, "    __atomic_store_n(&control_enabled, 1u, __ATOMIC_RELEASE);",
                '    (void)PE_parse_boot_argn("pclm10uitest", &control_input_enabled,\n'
                '                             sizeof(control_input_enabled));\n'
                '    control_input_enabled = control_input_enabled == 1;\n'
                '    __atomic_store_n(&control_enabled, 1u, __ATOMIC_RELEASE);')
    # Called only by the existing control worker; HID never runs under the USB lock.
    c = replace(c, "    if (native.status.phase != QCOM_USB_DEBUG_ACTIVE || !acquire(&flags)) return;",
                "    sxnu_input_expire(&control_input, counter());\n"
                "    if (native.status.phase != QCOM_USB_DEBUG_ACTIVE || !acquire(&flags)) return;")
    cpp += '\nextern "C" int\nsweet_hid_ready(void)\n{\n\treturn gSweetTouch && gSweetButtons;\n}\n'
    # Validate every anchor before changing any prepared source.
    shutil.copyfile(ROOT / "device/renoace/ui/QcomUsbInput.h", xnu / USB / "QcomUsbInput.h")
    protocol.write_text(h)
    worker.write_text(c)
    hid.write_text(cpp)
    prepare_screenshot_stride(xnu)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--xnu", required=True, type=Path)
    prepare(parser.parse_args().xnu)
