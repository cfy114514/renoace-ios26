from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BT = ROOT / "device/renoace/bluetooth"
PMEM = ROOT / "references/ios-flame/phone/wifi"


@unittest.skipUnless(shutil.which("cc") and (PMEM / "pmem.h").is_file(), "requires C compiler and pinned PMEM header")
class BluetoothTests(unittest.TestCase):
    def test_uart_fifo_and_failures(self):
        source = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "btuart.c"
/* Captured DT clock115 and pinned SM8150 provider, independent of btuart.c. */
#define HW_SE 0x00c8c000ull
#define HW_GCC 0x00100000ull
#define HW_RCG 0x11e4d8ull
#define HW_HALT 0x11e4d4ull
#define HW_VOTE 0x152014ull
#define HW_EAST 0x03500000ull

#define main btctl_main
#include "btctl.c"
#undef main
static struct { uint64_t pa; uint32_t value; } regs[256];
static unsigned nregs, fail_io, writes, pulses, pulse_bauds[2], ldo11, wrong_rail;
static unsigned tx_needed, tx_sent, stall_tx, sticky_abort, clock_reads, clock_stalled;
static uint8_t rx_data[512], tx_data[512];
static unsigned rx_len, rx_pos, tx_len;
static uint32_t *reg(uint64_t pa) {
    for (unsigned i = 0; i < nregs; ++i) if (regs[i].pa == pa) return &regs[i].value;
    assert(nregs < 256); regs[nregs].pa = pa; return &regs[nregs++].value;
}
int bt_initialize(struct bt_uart *u) { (void)u; return -ENOTSUP; }
void pm_init(void) {}
void delay_ms(unsigned ms) { (void)ms; }
int pm_rd(uint64_t pa, void *buf, size_t len) {
    assert(len == 4); assert(pa < HW_GCC + 0x1e274 || pa > HW_GCC + 0x1e35c); if (fail_io) return -1;
    if (pa == HW_GCC + 0x1e004 || pa == HW_HALT) ++clock_reads;
    if (pa >= HW_SE && pa < HW_SE + 0x1000) {
        assert(clock_reads >= 2);
        assert(!(*reg(HW_GCC + 0x1e004) & BIT(31)) && !(*reg(HW_HALT) & BIT(31)));
    }
    uint32_t value = *reg(pa);
    if (pa == HW_SE + 0x804) {
        unsigned left = rx_len - rx_pos;
        value = left ? BIT(31) | ((left % 4) << 28) | ((left + 3) / 4) : 0;
    } else if (pa == HW_SE + 0x780) {
        value = 0;
        for (unsigned i = 0; i < 4 && rx_pos < rx_len; ++i) value |= (uint32_t)rx_data[rx_pos++] << (8 * i);
    }
    memcpy(buf, &value, len); return 0;
}
int pm_wr(uint64_t pa, const void *buf, size_t len) {
    assert(len == 4); assert(pa < HW_GCC + 0x1e274 || pa > HW_GCC + 0x1e35c); if (fail_io) return -1;
    uint32_t value; memcpy(&value, buf, len); ++writes;
    if (pa == HW_SE + M_CLEAR) *reg(HW_SE + M_IRQ) &= ~value;
    else if (pa == HW_SE + S_CLEAR) *reg(HW_SE + S_IRQ) &= ~value;
    else *reg(pa) = value;
    if (pa == HW_VOTE && !clock_stalled) {
        *reg(HW_GCC + 0x1e004) &= ~BIT(31); *reg(HW_HALT) &= ~BIT(31);
    }
    if (pa == HW_RCG && (value & 1)) *reg(HW_RCG) &= ~1u;
    if (pa == HW_SE + 0x630) *reg(HW_SE + STATUS) |= BIT(12);
    if (pa == HW_SE + 0x634 && !sticky_abort) *reg(HW_SE + STATUS) &= ~BIT(12);
    if (pa == HW_SE + 0x604 && !sticky_abort) *reg(HW_SE + STATUS) &= ~BIT(0);
    if (pa == HW_SE + 0x600) { tx_needed = *reg(HW_SE + 0x270); tx_sent = 0; *reg(HW_SE + STATUS) |= 1; }
    if (pa == HW_SE + 0x700) {
        assert(tx_len < sizeof(tx_data)); tx_data[tx_len++] = (uint8_t)value;
        if (tx_needed == 1 && pulses < 2 && (value == 0xc0 || value == 0xfc)) {
            assert(*reg(HW_SE + 0x25c) & BIT(1));
            assert(*reg(HW_SE + 0x2ac) == (BIT(31) | BIT(1)));
            pulse_bauds[pulses++] = 7372800 / ((*reg(HW_SE + 0x48) >> 4) * 32);
        }
        if (++tx_sent == tx_needed && !stall_tx) { *reg(HW_SE + M_IRQ) |= 1; *reg(HW_SE + STATUS) &= ~1u; }
    }
    return 0;
}
int pm_rpmh(const char *name, unsigned count, const uint32_t *off, const uint32_t *value) {
    if (!strcmp(name, "ldoc11")) { assert(count == 3 && off[0] == 0); ldo11 = value[0]; }
    if (count == 3 && value[2] != 1) wrong_rail++;
    return 0;
}
static void reset(void) {
    memset(regs, 0, sizeof(regs)); nregs = fail_io = writes = pulses = 0;
    tx_needed = tx_sent = stall_tx = sticky_abort = rx_len = rx_pos = tx_len = ldo11 = wrong_rail = 0;
    clock_reads = clock_stalled = 0;
    *reg(HW_GCC + 0x1e004) = *reg(HW_HALT) = BIT(31);
    *reg(HW_SE + 0x68) = 2 << 8; *reg(HW_SE + 0xe24) = *reg(HW_SE + 0xe28) = (32u << 24) | (16u << 16);
    *reg(HW_VOTE) = BIT(4); /* Working touch SE0 vote must survive. */
}
int main(void) {
    struct bt_uart u; uint8_t byte;
    reset(); assert(!bt_uart_open(&u));
    assert((*reg(HW_VOTE) & (BIT(4) | BIT(7))) == (BIT(4) | BIT(7)));
    assert((*reg(HW_EAST + 43 * 0x1000) & 0x1ff) == 4 && (*reg(HW_EAST + 46 * 0x1000) & 0x1ff) == 4);
    assert((*reg(HW_EAST + 44 * 0x1000) & 0x1ff) == 5 && (*reg(HW_EAST + 45 * 0x1000) & 0x1ff) == 7);
    assert(!*reg(HW_SE + 0xe1c)); /* No external IRQ delivery in the polled backend. */
    assert(*reg(HW_SE + 0x258) == 0 && *reg(HW_SE + 0x284) == 0x4380e && *reg(HW_SE + 0x288) == 0xc3e0e);
    assert(!bt_uart_power_on(&u)); assert(pulses == 2 && pulse_bauds[0] == 2400 && pulse_bauds[1] == 115200);
    assert(ldo11 == 3312 && !wrong_rail && !*reg(HW_SE + 0x2ac));
    for (unsigned len = 1; len <= 67; ++len) {
        rx_pos = 0; rx_len = len;
        for (unsigned i = 0; i < len; ++i) rx_data[i] = (uint8_t)(i + len);
        /* Large bursts would overrun the actual 16-word FIFO; test short burst boundaries. */
        if (len > 64) { assert(bt_uart_getc(&u, &byte, 0) == -EIO); break; }
        for (unsigned i = 0; i < len; ++i) { assert(!bt_uart_getc(&u, &byte, 0)); assert(byte == (uint8_t)(i + len)); }
        assert(bt_uart_getc(&u, &byte, 0) == -ETIMEDOUT);
    }
    reset(); assert(!bt_uart_open(&u));
    uint8_t command[43]; for (unsigned i = 0; i < sizeof(command); ++i) command[i] = (uint8_t)i;
    assert(!bt_uart_write(&u, command, sizeof(command), 10)); assert(tx_len == sizeof(command) && !memcmp(command, tx_data, tx_len));
    assert(!bt_uart_close(&u) && !u.started);
    reset(); *reg(HW_RCG + 0x14) = 1; *reg(HW_RCG + 0x1c) = 0x2601; *reg(HW_RCG + 0x5c) = 384; *reg(HW_RCG + 0x9c) = ~(15625u - 384u) & 0xffff;
    assert(!bt_uart_open(&u)); assert(!bt_uart_close(&u));
    reset(); *reg(HW_RCG + 0x14) = 1; assert(bt_uart_open(&u) == -ENOTSUP);
    reset(); clock_stalled = 1; assert(bt_uart_open(&u) == -ETIMEDOUT && u.dead);
    reset(); *reg(HW_SE + 0x68) = 3 << 8; assert(bt_uart_open(&u) == -ENOTSUP && !u.started);
    reset(); *reg(HW_SE + STATUS) = BIT(12); assert(bt_uart_open(&u) == -EBUSY && !u.started);
    assert(!*reg(HW_RCG + 4)); /* Never change a busy sequencer's clock. */
    reset(); assert(!bt_uart_open(&u)); stall_tx = 1;
    assert(bt_uart_write(&u, command, 1, 0) == -EIO && u.dead); unsigned stopped = writes;
    assert(bt_uart_write(&u, command, 1, 1) == -EIO && writes == stopped);
    reset(); assert(!bt_uart_open(&u)); fail_io = 1;
    assert(bt_uart_getc(&u, &byte, 1) == -EIO && u.dead);
    reset(); assert(!bt_uart_open(&u)); sticky_abort = 1;
    assert(bt_uart_close(&u) == -ETIMEDOUT && u.dead);
    reset(); assert(!bt_uart_open(&u));
    const uint8_t response[] = {4, 0xff, 14, 0, 2, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12};
    memcpy(rx_data, response, sizeof(response)); rx_len = sizeof(response);
    assert(!version(&u)); assert(tx_len == 5 && tx_data[0] == 1 && tx_data[4] == 0x19);
    assert(!bt_uart_close(&u));
    reset(); assert(!bt_uart_open(&u)); rx_data[0] = 0; rx_len = 1; assert(version(&u) == -EPROTO);
    puts("UART FIFO, pulses, shared rail, HCI version and failure tests passed"); return 0;
}
'''
        with tempfile.TemporaryDirectory(dir=ROOT / "out/community-pclm10") as temp:
            path = Path(temp)
            test = path / "bt-test.c"
            binary = path / "bt-test"
            test.write_text(source)
            subprocess.run(["cc", "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-Wall", "-Wextra", "-Werror",
                            "-I" + str(BT), "-I" + str(PMEM), str(test), "-o", str(binary)], check=True)
            subprocess.run([str(binary)], check=True, timeout=10)


if __name__ == "__main__":
    unittest.main()
