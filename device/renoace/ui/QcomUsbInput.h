/* SPDX-License-Identifier: MIT */
#ifndef PCLM10_USB_INPUT_H
#define PCLM10_USB_INPUT_H
#include <stddef.h>
#include <stdint.h>

struct sxnu_input_event {
    uint16_t x, y;
    uint8_t down, home;
};
struct sxnu_input_state {
    uint64_t deadline;
    uint16_t x, y;
    uint8_t touch_down, home_down;
};

/* TOUCH uses d,xxxx,yyyy in physical panel pixels; HOME uses d. */
static inline int
sxnu_input_parse(const uint8_t *p, size_t size, int home, struct sxnu_input_event *out)
{
    struct sxnu_input_event event = {0};
    if (!p || !out || size != (home ? 1u : 11u) || p[0] < '0' || p[0] > '1')
        return 0;
    event.home = home != 0;
    event.down = p[0] - '0';
    if (!home) {
        if (p[1] != ',' || p[6] != ',') return 0;
        for (size_t i = 2; i < 6; ++i) {
            if (p[i] < '0' || p[i] > '9' || p[i+5] < '0' || p[i+5] > '9')
                return 0;
            event.x = event.x * 10u + p[i] - '0';
            event.y = event.y * 10u + p[i+5] - '0';
        }
        if (event.x > 1079u || event.y > 2399u) return 0;
    }
    *out = event;
    return 1;
}

extern void sweet_hid_touch(int finger, int down, int x, int y);
extern void sweet_hid_key(int key, int down);
extern int sweet_hid_ready(void);

static inline void
sxnu_input_release(struct sxnu_input_state *state)
{
    if (state->touch_down) sweet_hid_touch(9, 0, state->x, state->y);
    if (state->home_down) sweet_hid_key(3, 0);
    state->touch_down = state->home_down = 0;
    state->deadline = 0;
}

static inline void
sxnu_input_apply(struct sxnu_input_state *state, const struct sxnu_input_event *event,
                 uint64_t now, uint64_t timeout_ticks)
{
    if (event->home) {
        sweet_hid_key(3, event->down);
        state->home_down = event->down;
    } else {
        sweet_hid_touch(9, event->down, event->x, event->y);
        state->touch_down = event->down;
        state->x = event->x;
        state->y = event->y;
    }
    state->deadline = now + timeout_ticks;
}

static inline void
sxnu_input_expire(struct sxnu_input_state *state, uint64_t now)
{
    if (state->deadline && now >= state->deadline) sxnu_input_release(state);
}
#endif
