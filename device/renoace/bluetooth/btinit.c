/* WCN3990 firmware initialization over the board's verified FIFO interface. */
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <ctype.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "btuart.h"
#include "btinit.h"
#include "qbt.h"

struct initializer {
    struct bt_uart *uart;
    struct qbt *protocol;
    int error;
};

static void fail(struct initializer *context, int error)
{
    if (!context->error) context->error = error;
    if (context->protocol) qbt_fail(context->protocol, context->error);
}

static void *allocate(void *context, size_t size)
{
    (void)context;
    return calloc(1, size);
}

static void release(void *context, void *data, size_t size)
{
    (void)context; (void)size;
    free(data);
}

static uint64_t now_ns(void *context)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) {
        fail(context, -EIO);
        return UINT64_MAX;
    }
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static size_t uart_write(void *opaque, const uint8_t *data, size_t size)
{
    struct initializer *context = opaque;
    int rc = bt_uart_write(context->uart, data, size, 1000);
    if (rc) { fail(context, rc); return 0; }
    return size;
}

static bool uart_drained(void *opaque)
{
    /* The FIFO writer returns only after the hardware's command-done IRQ. */
    return !((struct initializer *)opaque)->uart->dead;
}

static int uart_speed(void *opaque, uint32_t baud)
{
    return bt_uart_speed(((struct initializer *)opaque)->uart, baud);
}

static int uart_flow(void *opaque, bool enabled)
{
    return bt_uart_flow(((struct initializer *)opaque)->uart, enabled);
}

static int clock_vote(void *context, bool enabled)
{
    (void)context;
    /* shortcut: keep clocks until a real RX wake interrupt replaces FIFO polling. */
    return enabled ? 0 : -EBUSY;
}

static void pump(void *opaque)
{
    struct initializer *context = opaque;
    for (unsigned i = 0; i < 1024 && !context->error; ++i) {
        uint8_t byte;
        int rc = bt_uart_getc(context->uart, &byte, 0);
        if (rc == -ETIMEDOUT) return;
        if (rc) { fail(context, rc); return; }
        if (qbt_receive(context->protocol, &byte, 1) != 1) {
            fail(context, -ENOBUFS);
            return;
        }
    }
}

static void wait_until(void *context, uint64_t deadline)
{
    uint64_t now = now_ns(context);
    if (deadline <= now) return;
    uint64_t remaining = deadline - now;
    struct timespec pause = {.tv_sec = 0, .tv_nsec = (long)(remaining < 1000000 ? remaining : 1000000)};
    nanosleep(&pause, NULL);
}

static size_t receive(void *context, const uint8_t *data, size_t size)
{
    (void)context; (void)data;
    /* This command initializes firmware only; it does not expose a native H4 service. */
    return size;
}

static int firmware_get(void *context, const char *name, const uint8_t **data, size_t *size)
{
    (void)context;
    *data = NULL; *size = 0;
    size_t length = strlen(name), digits;
    if (length == 16 && !memcmp(name, "qca/crbtfw", 10) && !strcmp(name + 12, ".tlv")) digits = 10;
    else if (length == 14 && !memcmp(name, "qca/crnv", 8) && !strcmp(name + 10, ".bin")) digits = 8;
    else return -EINVAL;
    if (!isxdigit((unsigned char)name[digits]) || !isxdigit((unsigned char)name[digits + 1])) return -EINVAL;
    char path[128];
    if (snprintf(path, sizeof(path), "%s%s", "/var/local/fw/", name) >= (int)sizeof(path)) return -ENAMETOOLONG;
    FILE *file = fopen(path, "rb");
    if (!file) return -errno;
    int rc = -EIO;
    uint8_t *bytes = NULL;
    if (!fseek(file, 0, SEEK_END)) {
        long count = ftell(file);
        if (count <= 0 || count > 2 * 1024 * 1024) rc = -EFBIG;
        else if (!fseek(file, 0, SEEK_SET)) {
            bytes = malloc((size_t)count);
            if (!bytes) rc = -ENOMEM;
            else if (fread(bytes, 1, (size_t)count, file) == (size_t)count) {
                *data = bytes; *size = (size_t)count; bytes = NULL; rc = 0;
            }
        }
    }
    free(bytes);
    if (fclose(file) && !rc) { free((void *)*data); *data = NULL; *size = 0; rc = -EIO; }
    return rc;
}

static void firmware_put(void *context, const uint8_t *data, size_t size)
{
    (void)context; (void)size;
    free((void *)data);
}

static void log_message(void *context, int level, const char *message)
{
    (void)context;
    fprintf(stderr, "PCLM10 QBT[%d]: %s\n", level, message);
}

static int native_address(uint8_t address[6])
{
    io_registry_entry_t chosen = IORegistryEntryFromPath(MACH_PORT_NULL, "IODeviceTree:/chosen");
    if (!chosen) return -ENOENT;
    CFTypeRef value = IORegistryEntryCreateCFProperty(chosen, CFSTR("mac-address-bluetooth0"), kCFAllocatorDefault, 0);
    IOObjectRelease(chosen);
    if (!value) return -ENOENT;
    int rc = -EINVAL;
    if (CFGetTypeID(value) == CFDataGetTypeID() && CFDataGetLength((CFDataRef)value) == 6) {
        const uint8_t *bytes = CFDataGetBytePtr((CFDataRef)value);
        if (bytes && !(bytes[0] & 1) && (bytes[0] | bytes[1] | bytes[2] | bytes[3] | bytes[4] | bytes[5])) {
            memcpy(address, bytes, 6);
            rc = 0;
        }
    }
    CFRelease(value);
    return rc;
}

int bt_initialize(struct bt_uart *uart)
{
    uint8_t address[6];
    int rc = native_address(address);
    if (rc) return rc;
    struct initializer context = {.uart = uart};
    struct qbt_platform platform = {
        .context = &context, .allocate = allocate, .release = release, .now_ns = now_ns,
        .uart_write = uart_write, .uart_drained = uart_drained, .uart_speed = uart_speed,
        .uart_flow = uart_flow, .clock = clock_vote, .pump = pump, .wait_until = wait_until,
        .receive = receive, .firmware_get = firmware_get, .firmware_put = firmware_put, .log = log_message,
    };
    context.protocol = qbt_create(&platform);
    if (!context.protocol) return -ENOMEM;
    rc = qbt_boot(context.protocol, 115200, address);
    if (context.error) rc = context.error;
    if (!rc) {
        struct qbt_info info;
        qbt_get_info(context.protocol, &info);
        fprintf(stderr, "PCLM10 Bluetooth: firmware initialized product=%#x soc=%#x rom=%#x patch=%#x; native transport not attached\n",
                info.product, info.soc, info.rom, info.patch);
    }
    qbt_destroy(context.protocol);
    return rc;
}
