import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
BT = ROOT / "device/renoace/bluetooth"
QBT = ROOT / "references/QcaBluetooth/include"


@unittest.skipUnless(shutil.which("cc") and (QBT / "qbt.h").is_file(),
                     "requires native C compiler and pinned QcaBluetooth header")
class BluetoothInitializerTests(unittest.TestCase):
    def test_production_callbacks_identity_firmware_and_errors(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "out/community-pclm10") as directory:
            temp = Path(directory)
            for folder in ("CoreFoundation", "IOKit", "fw/qca"):
                (temp / folder).mkdir(parents=True)
            (temp / "CoreFoundation/CoreFoundation.h").write_text(r'''
#pragma once
#include <stddef.h>
#include <stdint.h>
typedef const void *CFTypeRef;
typedef const void *CFDataRef;
#define CFSTR(value) (value)
#define kCFAllocatorDefault NULL
size_t CFGetTypeID(CFTypeRef);
size_t CFDataGetTypeID(void);
long CFDataGetLength(CFDataRef);
const uint8_t *CFDataGetBytePtr(CFDataRef);
void CFRelease(CFTypeRef);
''')
            (temp / "IOKit/IOKitLib.h").write_text(r'''
#pragma once
#include <CoreFoundation/CoreFoundation.h>
typedef unsigned io_registry_entry_t;
#define MACH_PORT_NULL 0
io_registry_entry_t IORegistryEntryFromPath(unsigned, const char *);
CFTypeRef IORegistryEntryCreateCFProperty(io_registry_entry_t, const char *, const void *, unsigned);
int IOObjectRelease(unsigned);
''')
            (temp / "fw/qca/crbtfw21.tlv").write_bytes(b"firmware-fixture")
            (temp / "fw/qca/crnv21.bin").write_bytes(b"")
            with (temp / "fw/qca/crnv22.bin").open("wb") as file:
                file.seek(2 * 1024 * 1024)
                file.write(b"x")
            production = (BT / "btinit.c").read_text()
            self.assertEqual(production.count('"/var/local/fw/"'), 1)
            production = production.replace('"/var/local/fw/"', json.dumps(str(temp / "fw") + "/"))
            (temp / "btinit-test-source.c").write_text(production)
            source = r'''
#include <assert.h>
#include "btinit-test-source.c"
struct qbt { int unused; };
static struct qbt protocol;
static uint8_t identity[]={2,1,2,3,4,5}, rx[]={4,0xff,3};
static unsigned chosen=1, property=1, type=1, io_releases, cf_releases;
static long identity_size=6;
static unsigned created, destroyed, booted, allocation_failure, inject_uart_failure;
static int boot_error, uart_error, receive_error, failed;
static unsigned rx_count, delivered;
static struct qbt_platform callbacks;
io_registry_entry_t IORegistryEntryFromPath(unsigned port,const char *path) {
    assert(!port && !strcmp(path,"IODeviceTree:/chosen")); return chosen;
}
CFTypeRef IORegistryEntryCreateCFProperty(unsigned object,const char *key,const void *allocator,unsigned options) {
    assert(object==1 && !strcmp(key,"mac-address-bluetooth0") && !allocator && !options);
    return property?identity:NULL;
}
int IOObjectRelease(unsigned object) { assert(object==1); io_releases++; return 0; }
size_t CFGetTypeID(CFTypeRef value) { assert(value==identity); return type; }
size_t CFDataGetTypeID(void) { return 1; }
long CFDataGetLength(CFDataRef value) { assert(value==identity); return identity_size; }
const uint8_t *CFDataGetBytePtr(CFDataRef value) { assert(value==identity); return identity; }
void CFRelease(CFTypeRef value) { assert(value==identity); cf_releases++; }
int bt_uart_speed(struct bt_uart *u,unsigned baud) { (void)u; return baud==115200?0:-EINVAL; }
int bt_uart_flow(struct bt_uart *u,int enabled) { (void)u; return enabled?0:-EBUSY; }
int bt_uart_write(struct bt_uart *u,const uint8_t *data,size_t size,unsigned timeout) {
    (void)u; assert(data && size && timeout==1000); return uart_error;
}
int bt_uart_getc(struct bt_uart *u,uint8_t *byte,unsigned timeout) {
    (void)u; assert(!timeout); if(uart_error)return uart_error;
    if(rx_count==sizeof(rx))return -ETIMEDOUT;
    *byte=rx[rx_count++]; return 0;
}
struct qbt *qbt_create(const struct qbt_platform *p) {
    callbacks=*p; created++; return allocation_failure?NULL:&protocol;
}
void qbt_destroy(struct qbt *q) { assert(q==&protocol); destroyed++; }
int qbt_boot(struct qbt *q,uint32_t baud,const uint8_t address[6]) {
    assert(q==&protocol && baud==115200 && !memcmp(address,identity,6)); booted++;
    if(inject_uart_failure) {
        const uint8_t command=1; uart_error=-EIO;
        assert(!callbacks.uart_write(callbacks.context,&command,1));
    }
    return boot_error;
}
void qbt_fail(struct qbt *q,int error) { assert(q==&protocol && error<0); failed=error; }
size_t qbt_receive(struct qbt *q,const uint8_t *data,size_t size) {
    assert(q==&protocol && data && size==1); if(receive_error)return 0;
    delivered++; return size;
}
void qbt_get_info(const struct qbt *q,struct qbt_info *info) {
    assert(q==&protocol); memset(info,0,sizeof(*info)); info->state=2;
}
int main(void) {
    uint8_t address[6]; memset(address,0xaa,6);
    assert(!native_address(address) && !memcmp(address,identity,6));
    assert(io_releases==1 && cf_releases==1);
    chosen=0; assert(native_address(address)==-ENOENT); chosen=1;
    property=0; assert(native_address(address)==-ENOENT); property=1;
    type=2; assert(native_address(address)==-EINVAL); type=1;
    identity_size=5; assert(native_address(address)==-EINVAL); identity_size=6;
    identity[0]=3; assert(native_address(address)==-EINVAL); identity[0]=2;
    memset(identity,0,6); assert(native_address(address)==-EINVAL);
    for(unsigned i=0;i<6;i++) {
        identity[i]=(uint8_t)i;
    }
    identity[0]=2;
    assert(!native_address(address));
    struct bt_uart uart={0}; struct initializer context={.uart=&uart,.protocol=&protocol};
    assert(!clock_vote(&context,true) && clock_vote(&context,false)==-EBUSY);
    assert(!uart_speed(&context,115200) && uart_speed(&context,3000000)==-EINVAL);
    assert(!uart_flow(&context,true) && uart_flow(&context,false)==-EBUSY);
    pump(&context); assert(rx_count==3 && delivered==3 && !context.error);
    rx_count=0; receive_error=1; pump(&context);
    assert(context.error==-ENOBUFS && failed==-ENOBUFS && rx_count==1);
    receive_error=0; context.error=0; uart_error=-EIO; pump(&context);
    assert(context.error==-EIO && failed==-EIO); uart_error=0;
    const uint8_t *data; size_t size;
    assert(!firmware_get(&context,"qca/crbtfw21.tlv",&data,&size));
    assert(size==16 && !memcmp(data,"firmware-fixture",16)); firmware_put(&context,data,size);
    assert(firmware_get(&context,"qca/crnv21.bin",&data,&size)==-EFBIG && !data && !size);
    assert(firmware_get(&context,"qca/crnv22.bin",&data,&size)==-EFBIG);
    assert(firmware_get(&context,"qca/crnv23.bin",&data,&size)==-ENOENT);
    assert(firmware_get(&context,"qca/../crnv21.bin",&data,&size)==-EINVAL);
    assert(firmware_get(&context,"qca/crnvGG.bin",&data,&size)==-EINVAL);
    assert(firmware_get(&context,"qca/hmtnv20.bin",&data,&size)==-EINVAL);
    assert(!bt_initialize(&uart) && booted==1 && created==1 && destroyed==1);
    allocation_failure=1; assert(bt_initialize(&uart)==-ENOMEM && destroyed==1); allocation_failure=0;
    boot_error=-ENOENT; assert(bt_initialize(&uart)==-ENOENT && destroyed==2); boot_error=0;
    inject_uart_failure=1; assert(bt_initialize(&uart)==-EIO && destroyed==3);
    puts("PASS: initializer callbacks, stable DT identity, bounded firmware input and cleanup");
    return 0;
}
'''
            test = temp / "initializer.c"
            binary = temp / "initializer"
            test.write_text(source)
            subprocess.run([
                "cc", "-std=c11", "-D_POSIX_C_SOURCE=200809L", "-O1", "-g",
                "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined",
                "-I" + str(temp), "-I" + str(BT), "-I" + str(QBT),
                str(test), "-o", str(binary)
            ], check=True)
            subprocess.run([str(binary)], check=True, timeout=15)


if __name__ == "__main__":
    unittest.main()
