#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include "pmem.h"
#include "btuart.h"
#include "btinit.h"

static long long milliseconds(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) return -1;
    return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static int next_byte(struct bt_uart *uart, uint8_t *byte, long long deadline)
{
    long long now = milliseconds();
    if (now < 0) return -EIO;
    if (now >= deadline) return -ETIMEDOUT;
    return bt_uart_getc(uart, byte, (unsigned)(deadline - now));
}

static int version(struct bt_uart *uart)
{
    const uint8_t command[] = {1, 0x00, 0xfc, 1, 0x19};
    int rc = bt_uart_write(uart, command, sizeof(command), 1000);
    if (rc) return rc;
    long long start = milliseconds();
    if (start < 0) return -EIO;
    const long long deadline = start + 3000;
    for (;;) {
        uint8_t type, event, size, data[255];
        if ((rc = next_byte(uart, &type, deadline))) return rc;
        /* IBS may already be enabled on a warm controller. */
        if (type == 0xfd) {
            const uint8_t ack = 0xfc;
            if ((rc = bt_uart_write(uart, &ack, 1, 100))) return rc;
            continue;
        }
        if (type == 0xfc || type == 0xfe) continue;
        if (type != 4) return -EPROTO;
        if ((rc = next_byte(uart, &event, deadline)) ||
            (rc = next_byte(uart, &size, deadline))) return rc;
        for (unsigned i = 0; i < size; ++i)
            if ((rc = next_byte(uart, &data[i], deadline))) return rc;
        /* WCN3990: vendor event {EDL_CMD_REQ_RES_EVT, EDL_APP_VER_RES_EVT, version[12]}. */
        if (event == 0xff && size == 14 && data[0] == 0 && data[1] == 2) {
            printf("WCN3990 version response:");
            for (unsigned i = 2; i < size; ++i) printf(" %02x", data[i]);
            puts("");
            return 0;
        }
        if (event == 0x0e && size >= 4 && data[1] == 0 && data[2] == 0xfc && data[3])
            return -EIO;
    }
}

int main(int argc, char **argv)
{
    if (argc != 2 || (strcmp(argv[1], "probe") && strcmp(argv[1], "initialize"))) {
        fprintf(stderr, "usage: btctl probe|initialize (PCLM10 only; sweetpmem=1, root, own firmware for initialize)\n");
        return 2;
    }
    fprintf(stderr, "PCLM10 Bluetooth: opening physical-memory interface\n");
    pm_init();
    struct bt_uart uart;
    int rc = bt_uart_open(&uart);
    if (!rc) {
        fprintf(stderr, "PCLM10 Bluetooth: powering controller\n");
        rc = bt_uart_power_on(&uart);
    }
    if (!rc) {
        if (!strcmp(argv[1], "initialize")) {
            fprintf(stderr, "PCLM10 Bluetooth: initializing WCN3990 firmware\n");
            rc = bt_initialize(&uart);
        } else {
            fprintf(stderr, "PCLM10 Bluetooth: requesting HCI version\n");
            rc = version(&uart);
        }
    }
    int close_rc = bt_uart_close(&uart);
    if (!rc) rc = close_rc;
    if (rc) fprintf(stderr, "PCLM10 Bluetooth %s failed: %s (%d)\n", argv[1], strerror(-rc), rc);
    return rc ? 1 : 0;
}
