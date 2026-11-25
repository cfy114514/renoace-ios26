/* PCLM10 GENI SE13, FIFO only. Register definitions follow OPPO's SM8150 driver. */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include "pmem.h"
#include "btuart.h"

#define SE 0x00c8c000ull
#define GCC 0x00100000ull
/* PCLM10 live DT binds SE13 to wrapper2 S3; S1 belongs to SE18. */
#define RCG (GCC + 0x1e4d8)
#define VOTE (GCC + 0x52014)
#define EAST 0x03500000ull
#define BIT(n) (1u << (n))
#define STATUS 0x40
#define M_IRQ 0x610
#define S_IRQ 0x640
#define M_CLEAR 0x618
#define S_CLEAR 0x648
#define M_ERRORS 0x3300000eu
#define S_ERRORS 0x03007e0eu

static int read32(struct bt_uart *u, uint64_t pa, uint32_t *value)
{
    if (u->dead || pm_rd(pa, value, sizeof(*value))) {
        u->dead = 1;
        return -EIO;
    }
    return 0;
}

static int write32(struct bt_uart *u, uint64_t pa, uint32_t value)
{
    if (u->dead || pm_wr(pa, &value, sizeof(value))) {
        u->dead = 1;
        return -EIO;
    }
    return 0;
}

static int update(struct bt_uart *u, uint64_t pa, uint32_t mask, uint32_t value)
{
    uint32_t old;
    if (read32(u, pa, &old)) return -EIO;
    return write32(u, pa, (old & ~mask) | value);
}

static int wait_clear(struct bt_uart *u, uint64_t pa, uint32_t mask)
{
    for (unsigned i = 0; i <= 100; ++i) {
        uint32_t value;
        if (read32(u, pa, &value)) return -EIO;
        if (!(value & mask)) return 0;
        if (i < 100) delay_ms(1);
    }
    u->dead = 1;
    return -ETIMEDOUT;
}

static int stop_rx(struct bt_uart *u)
{
    if (!u->started) return 0;
    if (write32(u, SE + 0x634, BIT(2))) return -EIO;
    /* Cancel only this backend's secondary command; never reset the QUP wrapper. */
    for (unsigned i = 0; i < 100; ++i) {
        uint32_t status;
        if (read32(u, SE + STATUS, &status)) return -EIO;
        if (!(status & BIT(12))) {
            u->started = 0;
            return write32(u, SE + S_CLEAR, 0xffffffffu);
        }
        delay_ms(1);
    }
    if (write32(u, SE + 0x634, BIT(1))) return -EIO;
    int rc = wait_clear(u, SE + STATUS, BIT(12));
    if (!rc) {
        u->started = 0;
        rc = write32(u, SE + S_CLEAR, 0xffffffffu);
    }
    return rc;
}

static int drain_rx(struct bt_uart *u)
{
    u->pending = 0;
    for (unsigned i = 0; i <= u->rx_depth; ++i) {
        uint32_t status, word;
        if (read32(u, SE + 0x804, &status)) return -EIO;
        unsigned count = status & 0x1ffffffu;
        if (!count) return 0;
        if (count > u->rx_depth || i == u->rx_depth) break;
        if (read32(u, SE + 0x780, &word)) return -EIO;
    }
    u->dead = 1;
    return -EIO;
}

int bt_uart_speed(struct bt_uart *u, unsigned baud)
{
    /* Both rates divide the stock 7.3728 MHz root exactly, at 32x oversampling. */
    if (baud != 2400 && baud != 115200) return -EINVAL;
    int rc = stop_rx(u);
    if (rc) return rc;
    if ((rc = drain_rx(u))) return rc;
    uint32_t cfg = ((7372800u / (baud * 32u)) << 4) | 1u;
    if (write32(u, SE + 0x48, cfg) || write32(u, SE + 0x4c, cfg) ||
        write32(u, SE + 0x630, BIT(27) | BIT(7))) return -EIO;
    u->started = 1;
    return 0;
}

int bt_uart_flow(struct bt_uart *u, int enabled)
{
    if (update(u, SE + 0x25c, BIT(1), enabled ? 0 : BIT(1))) return -EIO;
    return write32(u, SE + 0x2ac, enabled ? 0 : BIT(31) | BIT(1));
}

static int clocks(struct bt_uart *u)
{
    uint32_t dfs, cfg, m, n, status;
    fprintf(stderr, "PCLM10 UART: enabling SE13 clocks\n");
    if (update(u, VOTE, 0, BIT(1) | BIT(2) | BIT(7))) return -EIO;
    /* Accessing an unclocked SE can hang the SoC before it can report an error. */
    int rc = wait_clear(u, GCC + 0x1e004, BIT(31));
    if (!rc) rc = wait_clear(u, GCC + 0x1e4d4, BIT(31));
    if (rc) return rc;
    if (read32(u, SE + STATUS, &status) || read32(u, RCG + 0x14, &dfs)) return -EIO;
    fprintf(stderr, "PCLM10 UART: status=%#x dfs=%#x\n", status, dfs);
    if (status & (BIT(0) | BIT(12))) return -EBUSY;
    if (dfs & 1) {
        /* Keep ABL's DFS table intact. Accept only the known 7.3728 MHz level 0. */
        if (read32(u, RCG + 0x1c, &cfg) || read32(u, RCG + 0x5c, &m) ||
            read32(u, RCG + 0x9c, &n)) return -EIO;
        fprintf(stderr, "PCLM10 UART: DFS0 cfg=%#x m=%#x n=%#x\n", cfg, m, n);
        if ((cfg & 0x371f) != 0x2601 || (m & 0xffff) != 384 ||
            ((~n & 0xffff) + (m & 0xffff)) != 15625) return -ENOTSUP;
    } else {
        /* GPLL0 even = 300 MHz, HID /1, M/N = 384/15625 (stock frequency table). */
        if (write32(u, RCG + 8, 384) || write32(u, RCG + 12, ~(15625u - 384u) & 0xffff) ||
            write32(u, RCG + 16, ~15625u & 0xffff) ||
            update(u, RCG + 4, 0x10371f, 0x2601) || update(u, RCG, 0, 1)) return -EIO;
        rc = wait_clear(u, RCG, 1);
        if (rc) return rc;
    }
    /* s_ahb has HW clock gating, so its idle CLK_OFF bit is not a failure. */
    rc = wait_clear(u, GCC + 0x1e004, BIT(31));
    if (rc) return rc;
    return wait_clear(u, GCC + 0x1e4d4, BIT(31));
}

int bt_uart_open(struct bt_uart *u)
{
    memset(u, 0, sizeof(*u));
    int rc = clocks(u);
    if (rc) return rc;
    uint32_t fw, status, tx, rx, fifo;
    if (read32(u, SE + 0x68, &fw) || read32(u, SE + STATUS, &status) ||
        read32(u, SE + 0xe24, &tx) || read32(u, SE + 0xe28, &rx) ||
        read32(u, SE + 0x64, &fifo)) return -EIO;
    fprintf(stderr, "PCLM10 UART: firmware=%#x status=%#x fifo=%#x tx=%#x rx=%#x\n",
            fw, status, fifo, tx, rx);
    if (((fw >> 8) & 0xff) != 2 || (fifo & 1)) return -ENOTSUP;
    if (status & (BIT(0) | BIT(12))) return -EBUSY;
    u->tx_depth = (tx >> 16) & 0x3f;
    u->rx_depth = (rx >> 16) & 0x3f;
    if (((tx >> 24) & 0x3f) != 32 || ((rx >> 24) & 0x3f) != 32 ||
        u->tx_depth < 4 || u->rx_depth < 4) return -ENOTSUP;
    for (unsigned gpio = 43; gpio <= 46; ++gpio) {
        uint64_t pa = EAST + gpio * 0x1000ull;
        fprintf(stderr, "PCLM10 UART: configuring GPIO%u at %#llx\n", gpio, (unsigned long long)pa);
        /* Live DT: 2 mA, CTS/RX no bias, RTS pull-down, TX pull-up. */
        unsigned bias = gpio == 44 ? 1 : gpio == 45 ? 3 : 0;
        if (update(u, pa, 0x1ff, (1u << 2) | bias)) return -EIO;
    }
    /* TX packs one byte, RX four, LSB first: se_get_packing_config(8, 1/4, false). */
    const struct { uint32_t reg, value; } init[] = {
        {0x7c, 0}, {0xe18, 0}, {0xe1c, 0},
        {0x614, M_ERRORS | 0x3f | BIT(30)}, {0x644, S_ERRORS | 0x3f | BIT(26) | BIT(27)},
        {0x258, 0}, {0x260, 0x0f}, {0x264, 0},
        {0x284, 0x4380e}, {0x288, 0xc3e0e},
        {M_CLEAR, 0xffffffffu}, {S_CLEAR, 0xffffffffu},
        {0x24, 0x7f}, {0x20, 1}, {0x22c, 0}, {0x25c, 0},
        {0x268, 8}, {0x26c, 0}, {0x280, 0}, {0x28c, 8},
        {0x294, 160}, {0x2a4, 0}, {0x2a8, 0}, {0x2ac, 0},
        {0x80c, 2}, {0x810, u->rx_depth / 2}, {0x814, u->rx_depth - 2},
    };
    fprintf(stderr, "PCLM10 UART: initializing FIFO registers\n");
    if (update(u, SE + 0x28, 0, 0x7f) || update(u, SE + 0xe30, 0, 0xf)) return -EIO;
    for (unsigned i = 0; i < sizeof(init) / sizeof(init[0]); ++i)
        if (write32(u, SE + init[i].reg, init[i].value)) return -EIO;
    fprintf(stderr, "PCLM10 UART: starting RX at 115200\n");
    return bt_uart_speed(u, 115200);
}

int bt_uart_write(struct bt_uart *u, const uint8_t *data, size_t size, unsigned timeout_ms)
{
    if (!u->started || u->dead) return -EIO;
    if (!data || !size || size > 0xffffff || timeout_ms > 10000) return -EINVAL;
    uint32_t status;
    if (read32(u, SE + STATUS, &status)) return -EIO;
    if (status & BIT(0)) return -EBUSY;
    if (write32(u, SE + M_CLEAR, 0xffffffffu) ||
        write32(u, SE + 0x270, (uint32_t)size) || write32(u, SE + 0x600, BIT(27))) return -EIO;
    size_t sent = 0;
    for (unsigned t = 0; t <= timeout_ms; ++t) {
        uint32_t irq, count;
        if (read32(u, SE + M_IRQ, &irq) || read32(u, SE + 0x800, &count)) return -EIO;
        count &= 0xfffffff;
        if ((irq & M_ERRORS) || count > u->tx_depth) break;
        if (irq & 1) {
            if (sent != size) break;
            return write32(u, SE + M_CLEAR, irq);
        }
        while (sent < size && count++ < u->tx_depth)
            if (write32(u, SE + 0x700, data[sent++])) return -EIO;
        if (t < timeout_ms) delay_ms(1);
    }
    /* An incomplete transmission cannot be safely continued by the next caller. */
    if (write32(u, SE + 0x604, BIT(1))) return -EIO;
    int rc = wait_clear(u, SE + STATUS, BIT(0));
    u->dead = 1;
    return rc ? rc : -EIO;
}

int bt_uart_getc(struct bt_uart *u, uint8_t *byte, unsigned timeout_ms)
{
    if (!byte || timeout_ms > 10000) return -EINVAL;
    if (!u->started || u->dead) return -EIO;
    for (unsigned t = 0; t <= timeout_ms; ++t) {
        if (u->pending) {
            *byte = (uint8_t)u->word;
            u->word >>= 8;
            --u->pending;
            return 0;
        }
        uint32_t irq, status;
        if (read32(u, SE + S_IRQ, &irq) || read32(u, SE + 0x804, &status)) return -EIO;
        unsigned count = status & 0x1ffffffu, last = (status >> 28) & 7;
        if ((irq & S_ERRORS) || count > u->rx_depth || last > 4) {
            u->dead = 1;
            return -EIO;
        }
        if (count) {
            if (read32(u, SE + 0x780, &u->word)) return -EIO;
            u->pending = (count == 1 && (status & BIT(31)) && last) ? last : 4;
            if (write32(u, SE + S_CLEAR, irq & (BIT(26) | BIT(27)))) return -EIO;
            /* Return a cached byte in this iteration, including timeout_ms == 0. */
            *byte = (uint8_t)u->word;
            u->word >>= 8;
            --u->pending;
            return 0;
        }
        if (t < timeout_ms) delay_ms(1);
    }
    return -ETIMEDOUT;
}

int bt_uart_power_on(struct bt_uart *u)
{
    if (!u->started || u->dead) return -EIO;
    const struct { const char *name; uint32_t mv; } rails[] = {
        {"ldoa7", 1800}, {"ldoc2", 1304}, {"ldoc11", 3312},
    };
    /* Shared with WLAN: never drop shared rails in an error/close path. */
    for (unsigned i = 0; i < sizeof(rails) / sizeof(rails[0]); ++i) {
        uint32_t off[] = {0, 8, 4}, val[] = {rails[i].mv, 7, 1};
        int rc = pm_rpmh(rails[i].name, 3, off, val);
        if (rc) return -rc;
    }
    uint32_t off = 4, val = 1;
    int rc = pm_rpmh("rfclka2", 1, &off, &val);
    if (rc) return -rc;
    delay_ms(10);
    const uint8_t off_pulse = 0xc0, on_pulse = 0xfc;
    if ((rc = bt_uart_speed(u, 2400)) || (rc = bt_uart_flow(u, 0)) ||
        (rc = bt_uart_write(u, &off_pulse, 1, 100)) || (rc = bt_uart_flow(u, 1))) return rc;
    delay_ms(10);
    if ((rc = bt_uart_speed(u, 115200)) || (rc = bt_uart_flow(u, 0)) ||
        (rc = bt_uart_write(u, &on_pulse, 1, 100)) || (rc = bt_uart_flow(u, 1))) return rc;
    delay_ms(100);
    /* Reopen RX after the power pulse, as Linux qca_port_reopen does. */
    return bt_uart_speed(u, 115200);
}

int bt_uart_close(struct bt_uart *u)
{
    return stop_rx(u);
}
