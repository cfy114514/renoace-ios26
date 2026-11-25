/* Kernel services are stubbed; the station, callback and event bodies are production C. */
#include <assert.h>
#include <errno.h>
#include <pthread.h>
#include <setjmp.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define KERNEL 1
#include <sys/redwood_sta.h>
#include "radio-types.h"
#include "event-types.h"

#define __unused __attribute__((unused))
#define EAUTH 80
#define LCK_GRP_DECLARE(name, label) int name __unused
#define LCK_MTX_DECLARE(name, group) pthread_mutex_t name = PTHREAD_MUTEX_INITIALIZER
#define LCK_SLEEP_DEFAULT 0
#define THREAD_UNINT 0
#define Z_WAITOK 0
#define Z_ZERO 0
#define KERN_SUCCESS 0
typedef void *event_t;
typedef int thread_t;
typedef int wait_result_t;
static pthread_mutex_t fw_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_mutex_t apple80211_lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned result_next, join_result;
static jmp_buf idle;
static _Thread_local bool held_sta, held_fw, held_link;
static atomic_bool radio_up;
static struct flame_wlan_bss radio_bss;
static struct redwood_sta_bss sta_joined_bss;
static int sta_last_error;
static unsigned links, assocs, powers, sequence;
static unsigned last_link_sequence, last_assoc_sequence;
static struct apple80211_link_changed last_link;
static int operation, operation_error;
static bool leave_fails, power_keeps_radio, power_fails;
static void lck_mtx_lock(pthread_mutex_t *lock);
static void lck_mtx_unlock(pthread_mutex_t *lock);
static void lck_mtx_sleep(pthread_mutex_t *lock, int how, event_t event, int flags);
static void thread_wakeup(event_t event __unused) {}
static void *kalloc_data(size_t size, int flags __unused) { return calloc(1, size); }
static void kfree_data(void *p, size_t size __unused) { free(p); }
static void redwood_wifi_tell(const char *s __unused) {}
static int kernel_thread_start(void (*f)(void *, wait_result_t) __unused,
                              void *arg __unused, thread_t *thread) { *thread = 1; return 0; }
static void thread_deallocate(thread_t thread __unused) {}
void thread_set_thread_name(thread_t thread __unused, const char *name __unused) {}
static void post(uint32_t code, const void *data, uint32_t length);

#include "station-under-test.c"

static void lck_mtx_lock(pthread_mutex_t *lock)
{
    if (lock == &sta_link_lock) { assert(!held_sta && !held_fw && !held_link); held_link = true; }
    if (lock == &sta_lock) { assert(!held_sta); held_sta = true; }
    if (lock == &fw_lock) { assert(!held_fw && !held_sta); held_fw = true; }
    assert(pthread_mutex_lock(lock) == 0);
}

static void lck_mtx_unlock(pthread_mutex_t *lock)
{
    assert(pthread_mutex_unlock(lock) == 0);
    if (lock == &sta_link_lock) { assert(held_link); held_link = false; }
    if (lock == &sta_lock) { assert(held_sta); held_sta = false; }
    if (lock == &fw_lock) { assert(held_fw); held_fw = false; }
}

static void lck_mtx_sleep(pthread_mutex_t *lock, int how __unused,
                          event_t event __unused, int flags __unused)
{
    assert(lock == &sta_lock && !sta_calls && sta_reads == 0);
    lck_mtx_unlock(lock);
    longjmp(idle, 1);
}

static void post(uint32_t code, const void *data, uint32_t length)
{
    /* Production event encoding re-enters state(); no state/radio lock may escape. */
    assert(!held_sta && !held_fw);
    sequence++;
    if (code == EVENT_LINK_CHANGED) {
        assert(held_link && length == sizeof(last_link));
        last_link = *(const struct apple80211_link_changed *)data;
        last_link_sequence = sequence;
        links++;
    } else if (code == EVENT_ASSOC_DONE) {
        assert(length == 0); assocs++; last_assoc_sequence = sequence;
    } else if (code == EVENT_POWER_CHANGED) {
        assert(length == 0); powers++;
    } else {
        assert(code == EVENT_SSID_CHANGED || code == EVENT_BSSID_CHANGED || code == EVENT_SCAN_DONE);
    }
}

#include "event-under-test.c"

static bool flame_wlan_joined(void) { return atomic_load(&radio_up); }
static bool flame_wlan_link_bss(struct flame_wlan_bss *out)
{
    lck_mtx_lock(&fw_lock);
    bool up = atomic_load(&radio_up);
    if (up) *out = radio_bss;
    lck_mtx_unlock(&fw_lock);
    return up;
}
static void redwood_net_link_state(bool up __unused) { assert(!held_fw); }

#include "radio-under-test.c"

static void radio_link(bool up)
{
    /* FW_LINK and fw_close release fw_lock before invoking this callback. */
    lck_mtx_lock(&fw_lock);
    atomic_store(&radio_up, up);
    lck_mtx_unlock(&fw_lock);
    sta_link_changed(up);
}

static int fake_join(const struct redwood_sta_join *what __unused)
{
    if (operation == 1) {
        radio_link(true);
    } else if (operation == 2) {
        radio_link(true);
        radio_link(false); /* Link lost before a delayed successful request completion. */
    }
    sta_last_error = operation_error;
    return operation_error;
}
static int fake_leave(void)
{
    if (leave_fails) return EIO;
    radio_link(false);
    return 0;
}
static int fake_power(bool on)
{
    if (power_fails) return EIO;
    if (!on && !power_keeps_radio) radio_link(false);
    return 0;
}
static int fake_scan(const struct redwood_sta_scan *scan __unused) { return 0; }
static void fake_heard(void (*each)(const struct redwood_sta_bss *, void *) __unused,
                       void *context __unused) {}
static unsigned fake_channels(struct redwood_sta_channel *channels __unused,
                              unsigned most __unused) { return 0; }
static const struct redwood_sta_ops fixture_ops = {
    .state = sta_state, .join = fake_join, .leave = fake_leave, .power = fake_power,
    .scan = fake_scan, .heard = fake_heard, .channels = fake_channels,
};
static void drain(void)
{
    if (setjmp(idle) == 0) sta_runs(NULL, 0);
    assert(!held_sta && !held_fw && !held_link && !sta_calls);
}
static void request_join(void)
{
    struct redwood_sta_join request = {0};
    assert(redwood_sta_ask_join(&request) == 0);
    drain();
}
static void *repeat_up(void *arg __unused)
{
    for (unsigned i = 0; i < 100; i++) redwood_sta_link_changed(1);
    return NULL;
}

int main(int argc, char **argv)
{
    assert(argc == 2);
    radio_bss.rssi = -35;
    radio_bss.frequency = 2457;
    radio_bss.ssid_length = 1;
    radio_bss.ssid[0] = 'x'; /* Synthetic fixture; never reads a device configuration. */
    redwood_sta_attach(&fixture_ops);
    assert(powers == 1 && links == 0 && assocs == 0);
    if (!strcmp(argv[1], "auto")) {
        radio_link(true);
        assert(links == 1 && !last_link.down && last_link.rssi == -35 && assocs == 0);
        radio_link(true);
        assert(links == 1);
        sta_last_error = EAUTH;
        radio_link(false); /* An old join error must not hide a later physical loss. */
        assert(links == 2 && last_link.down && last_link.involuntary && last_link.rssi == 0);
        radio_link(false);
        assert(links == 2);
        sta_joined_bss.ssid_length = 1; sta_joined_bss.rssi = -80;
        radio_bss.rssi = -47;
        radio_link(true);
        assert(links == 3 && last_link.rssi == -47 && assocs == 0);
    } else if (!strcmp(argv[1], "manual")) {
        operation = 1;
        request_join();
        assert(links == 1 && assocs == 1 && join_result == 1);
        assert(last_link_sequence < last_assoc_sequence && last_link.rssi == -35);
        request_join();
        assert(links == 1 && assocs == 2);
    } else if (!strcmp(argv[1], "failed-join")) {
        operation_error = EAUTH;
        request_join();
        assert(links == 0 && assocs == 1 && join_result == 21);
        radio_link(true);
        operation_error = ETIMEDOUT;
        request_join(); /* Failed request while an established link survives. */
        assert(links == 1 && assocs == 2 && join_result == 9);
        radio_link(false);
        assert(links == 2 && last_link.down);
        radio_link(true);
        redwood_sta_lost(1); /* EPERM must never turn into LINK up (status 1). */
        assert(links == 3 && !last_link.down);
    } else if (!strcmp(argv[1], "late-completion")) {
        operation = 2;
        request_join();
        assert(links == 2 && last_link.down && assocs == 1);
        assert(last_link_sequence < last_assoc_sequence);
        radio_link(true);
        redwood_sta_link_changed(0); /* Stale leave completion cannot undo a new link. */
        assert(links == 3 && !last_link.down);
    } else if (!strcmp(argv[1], "leave")) {
        radio_link(true);
        assert(redwood_sta_ask_leave() == 0);
        drain();
        assert(links == 2 && last_link.down && !last_link.involuntary);
        radio_link(true);
        leave_fails = true;
        assert(redwood_sta_ask_leave() == 0);
        drain();
        assert(links == 3 && !last_link.down);
        assert(redwood_sta_ask_leave() == 0);
        radio_link(false); /* Physical callback before worker picks up queued leave. */
        assert(links == 4 && !last_link.involuntary);
        drain();
        assert(links == 4);
    } else if (!strcmp(argv[1], "power")) {
        radio_link(true);
        assert(redwood_sta_ask_power(false) == 0);
        drain();
        assert(links == 2 && last_link.down && !last_link.involuntary);
        radio_link(true); /* Ignore a late physical up while disabled. */
        assert(links == 2);
        assert(redwood_sta_ask_power(true) == 0);
        drain(); /* Re-enabled, still physically joined: report observed state. */
        assert(links == 3 && !last_link.down && assocs == 0);
        power_keeps_radio = true; /* flame's current power callback is a no-op. */
        assert(redwood_sta_ask_power(false) == 0);
        drain();
        assert(links == 4 && last_link.down);
        assert(redwood_sta_ask_power(true) == 0);
        drain();
        assert(links == 5 && !last_link.down);
        power_fails = true;
        assert(redwood_sta_ask_power(false) == 0);
        drain();
        assert(links == 5); /* A failed power operation supplies no new LINK event. */
    } else if (!strcmp(argv[1], "unknown-signal")) {
        radio_bss.rssi = 0; radio_bss.frequency = 0;
        radio_link(true);
        assert(links == 1 && last_link.rssi == 0 && assocs == 0);
    } else if (!strcmp(argv[1], "concurrent")) {
        pthread_t threads[8];
        atomic_store(&radio_up, true);
        for (unsigned i = 0; i < 8; i++) assert(!pthread_create(&threads[i], NULL, repeat_up, NULL));
        for (unsigned i = 0; i < 8; i++) assert(!pthread_join(threads[i], NULL));
        assert(links == 1 && last_link.rssi == -35 && assocs == 0);
    } else {
        assert(0);
    }
    assert(!held_sta && !held_fw && !held_link);
    return 0;
}
