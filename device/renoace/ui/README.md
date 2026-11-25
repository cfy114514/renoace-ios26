# Phone Settings regression

The user authorized operating and capturing the phone. This interface does not
interact with the Windows desktop. It adds only touch and Home events to the
existing physical USB control worker, behind `pclm10uitest=1`; there is no shell
or network listener.

`tools/prepare_renoace_gpu.py` calls `tools/prepare_renoace_ui.py`. The kernel
builder records the protocol, worker, input helper and HID source hashes.
Commands retain the current USB session, strict next-sequence check, CRC and
128-byte bound. This is a physical debug interface, not cryptographic client
authentication. Input occurs only after a reply is queued and sequence committed.
The tests use finger 9; avoid simultaneous physical touches. Contacts/Home release after two seconds
without input and on USB session rotation. Acknowledgment means queued input,
not a verified UI effect.

From the workspace:

```powershell
python tools/renoace_phone_ui.py home --screenshot
python tools/renoace_phone_ui.py tap 500 1000 --screenshot
python tools/renoace_phone_ui.py swipe 880 1300 200 1300 --observe 10
python tools/renoace_phone_ui.py desktop --screenshot
python tools/renoace_phone_ui.py desktop-drag --observe 12 --screenshot
```

`home` sends one Consumer Menu press and release, then uses a four-packet
bottom-edge flick: down at `(540,2390)`, moves to
`(540,1900)` and `(540,1400)`, then release at `(540,1400)`. Each packet waits
for its ACK; there is no added drain between packets. After release, it waits
two seconds. The Menu pair is recorded in `result.home_wake`. Both replies
must acknowledge queued input before the flick starts. An uncertain press
gets one release attempt at a fresh sequence, and the original error is
retained. `desktop` and `desktop-drag` use the same navigation before the
measured gestures. The combined sequence reached the desktop on attempt 182
in `phone-ui-20261118T114128Z`.
SweetHID latches `FromEdgeTip` at initial contact using physical panel edges;
its bottom condition is `y > 2399 - 48` (`y > 2351`). The earlier y=2350 start
does not qualify; y=2390 does. This establishes the edge flag, not UI success.
These navigation TOUCH records are stored in `result.navigation_events`;
`result.events` contains only the requested tap/swipe or benchmark contacts.
Both record host timing, console byte ranges, and ACK session/sequence.
The continuous analyzer validates every navigation and measured TOUCH ACK,
but derives held windows and cadence only from `events`. Older captures without
`navigation_events` remain supported. `desktop-drag` holds for 30 seconds.

ACKs do not establish that the desktop was reached. The attempt47 capture
`phone-ui-20261114T073842Z` had zero backboardd commits during its gestures and
cannot support a desktop performance conclusion. The parent thread confirmed
the desktop in `phone-ui-20261114T074128Z/phone.png` after the earlier y=2350
swipe, but `phone-ui-20261114T081248Z/phone.png` showed App Library search after
that same path. It therefore does not establish reliable Home navigation.
The parent thread confirmed App Switcher in
`phone-ui-20261114T081817Z/phone.png` after the interpolated y=2390-to-1150
swipe. That result prompted the shorter flick; excessive gesture duration
is a hypothesis, and the new flick still requires real-phone acceptance.

`phone-ui-20261114T081012Z/phone.png` shows a CoverSheet/lock-screen appearance;
the image alone cannot distinguish an actual lock from Notification Center.
Unlocking a passcode-free lock screen remains unverified.
An ACK proves neither unlock nor arrival at
the desktop. Inspect the resulting phone screenshot before running a benchmark.
The helper keeps `ui_effect_verified=false`,
including when all navigation ACKs succeed or a screenshot is saved.

Choose tap coordinates from a freshly inspected **phone** screenshot, accounting
for its pixel dimensions. Do not reuse guessed menu coordinates between pages.
The host acquires fresh HELLO/STATUS and never retries a mutating command.
There must be only one CDC reader at a time.

At attempt 42, screenshots still use the original framebuffer registration stride.
Use the existing `out/community-pclm10/decode-phone-stride.py` on the returned PNG;
it preserves captured pixels but cannot recover the last 18 missing rows.
Do not infer live UI position from an undecoded skewed capture.

Attempt43 updates the registered pitch when GPU scanout changes to 4352 bytes.
The original mapping bounds remain enforced, and a concurrent pitch transition
rejects the capture. Its phone capture is intact at 1080x2400: use `phone.png`
directly, without the old stride decoder. The desktop command also records
console byte offsets around its gestures so complete measurement windows can be
distinguished from partial ones.

`../settings-tests.json` contains functional assertions for the priority cases.
`tools/inventory_renoace_settings.py` generates additional traceable cases from
extracted iOS specifiers. Static rows do not prove runtime visibility or coverage
of dynamically generated pages. No host test marks a phone option passed.
For each executed case retain initial state, actions, actual visible effect,
process/kernel faults, persistence, restoration, and evidence paths. Reboot
persistence remains pending until a separately announced phone reboot.

The first priority remains desktop rendering and the previously reported Bold
Text freeze. Hardware-dependent functions need the real driver and corresponding
physical effect. Account, emergency-call and erase actions are not navigation
smoke tests.

Attempt42's Bold Text test changed the switch and visible font weight, but
returning to Settings and reopening Display & Brightness reset it to off.
This is a failed persistence case, despite responsive navigation and no
identified crash in the captured windows. See `settings-tests.json` for evidence.
