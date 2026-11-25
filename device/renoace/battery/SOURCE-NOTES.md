# PCLM10 gauge protocol provenance

Only protocol inputs: the three fixed vendor blobs listed by
`out/community-pclm10/battery-vendor-source/sources.json`, and
`out/community-pclm10/agent-battery-board-review/REGISTER-FOLLOWUP.md`.
The manifest also pins `oppo_charger.c` for the charger current convention.
The blobs are from commit `289d6118ef783a281a8ecf0378e3c560ff6976c4`.
Their SHA-256 hashes were verified before implementation; the native regression
rechecks both SHA-256 and Git blob SHA-1 against the manifest.

| Blob | SHA-256 |
| --- | --- |
| `oppo_bq27541.c` | `95c815b32545e4a0e73667d23346671ad1656cd80431a85b217d0eb6eaadbcda` |
| `oppo_bq27541.h` | `bc0989f83178f33d2b2154ea2a99c9191a169fc392b764684486b8227ca9fbf3` |
| `smb5-reg.h` | `ac0bcae39d254be4360878d6ba0cecba29222cc44fcff2588622967ff4f4f6a0` |
| `oppo_charger.c` | `87a3632b1f40300f2f5aee088c4b62dfd49b3993af862a0a612b47c6c0387641` |

Line numbers below refer to those fixed blobs, not the new header.

| Behavior | Source |
| --- | --- |
| Device-type query `00 <- 0001`, response at `00`, 66 microsecond delay | `oppo_bq27541.c:803-806`, `oppo_bq27541.h:138-144` |
| Named hardware IDs `0541`, `0421`, `FFA5`, `0602` | `oppo_bq27541.h:160-163` |
| BQ27541/ZY0602 temperature `06`, voltage `08`, current `14`, SOC `2c` | `oppo_bq27541.c:649-664`, `oppo_bq27541.h:33-53` |
| BQ27411 temperature `02`, voltage `04`, current `10`, SOC `1c` | `oppo_bq27541.c:714-727`, `oppo_bq27541.h:97-108` |
| FFA5 keeps default table except current `0c` | `oppo_bq27541.c:827-828`, `oppo_bq27541.h:25-27` |
| Dual-cell selector `3e <- 0071`, wait 1000 microseconds, four bytes at `40`, two LE16 values, max/min | `oppo_bq27541.c:1486-1498`, `oppo_bq27541.h:227-230` |
| Temperature in tenths Celsius is raw minus 2731; centiC multiplies by 10 | `oppo_bq27541.c:406-423`, `oppo_bq27541.h:90`, follow-up temperature row |
| Current raw word is two's complement; vendor getter subsequently negates it | `oppo_bq27541.c:493-518`, follow-up current rows |

The header recognizes only the four named device IDs; vendor fallback for
arbitrary IDs is deliberately rejected. `dual_cell` is the caller's board mode,
as in the vendor path; the flag does not prove MAC support on every known ID.
Single-cell sampling sets min and max to the same voltage. Dual-cell sampling
uses both cell voltages and never reads or halves the standard voltage word.

The only writes are the two query selectors above. No status, firmware,
enable-IT, calibration, unseal, flash, charger or protection-setting command is
included. `smb5-reg.h` is hash-checked for the fixed source set but contributes
no gauge register semantics and no SMB accesses to this implementation.

Required failures clear the entire output and return false. Successful reads
must have SOC in 0..100 and every cell in the inclusive 2500..5500 mV window
specified by the caller's task. These are measurement acceptance checks, not
protection thresholds. Optional read errors leave their value zero and their
valid flag false; no cached or synthetic fallback is published.

`raw_current_ma` preserves the raw signed integer, without the vendor getter's
negation. `oppo_charger.c:4628` tests negative `icharging` for the charging/full
path, consistent with a positive raw charging value before the getter negation.
The physical direction and IOPM sign mapping still require phone measurements.
There are no guessed raw temperature/current sentinels, so the
optional valid flags mean only that the bus read succeeded. The bool return
means required protocol collection and range checks passed, never physical
verification or permission to enable SweetBattery.

The power-only package leaves `sweetbattery=1` absent. Default polling reads
PM8150B SID2 status, updates USB/plugin state independently, and does not touch
the GPIO gauge bus. The host APSD gate in `SweetBattery.cpp` is diagnostic
containment, not VOOC permission or proof of bus ownership. Temperature
plausibility, current polarity, real capacity and orderly shutdown remain
unqualified; the legacy percentage scale and initial SOC fallback are marked
estimated rather than claimed as measured.

The including translation unit provides `uint8_t`, `uint16_t`, `int32_t`, `bool`,
the three static bus helpers and `IODelay(unsigned)` before this header.
There is no standard-library, IOKit, allocation or callback dependency in it.
Bus lifetime, serialization across the entire query/sample sequence, hardware
read permissions and publishing policy belong to the caller.

## Recovery charging comparison

The saved `local-device/20261112T135742Z/recovery.img` matches its backup
manifest (SHA-256
`8c951baaceed969b29877bc9090d5872ecad0df4cb0e13c2c27c111f5c8ae009`).
Its 4.14.334 kernel contains `mp2650_driver_probe`, `mp2650_kick_wdt`,
and `batt_bq28z610`. Its ramdisk declares `/charger -r` and starts the
Android Health HAL. The attached Recovery identified itself as TWRP for
OP4A89/PCLM10 and reported the same 4.14.334-Art_Chen-R3.1 kernel release.
A read-only hash of its 100,663,296-byte recovery partition matched the
backup. The first 80,257,024 bytes of its boot partition matched 264.

The pinned 19081 Linux probe selects `svooc_oppo_get_chg_ops()` for the
two-cell DT configuration. That selects `mp2650_chg_ops`. The MP2650
probe runs initialization and the shared charging policy owns
temperature, input limits, charge enable, and watchdog servicing. The
source locations are `oppo_battery_msm8150Q.c:14716–14734`,
`oppo_mp2650.c:1449–1506,1614–1685,1921–1945` and
`oppo_charger.c:2737–2764,5414`. The Recovery kernel build differs from
the public source pin, so the stock source is a reference, not a
byte-for-byte match.

The saved 264 boot reports `usb=16/1 path=149/1 chg=71/1`.
`path=0x95` selects USB, marks input valid, and has the USB suspend bit
clear. `chg=0x47` reports the internal SMB5 stage disabled. Neither
record supplies the external MP2650 stage or battery current.

With a full Recovery ADB shell on the target, capture the baseline using:

```powershell
$stamp = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ')
python -X utf8 -B tools/renoace_recovery_power.py --output "local-device/recovery-power-$stamp.jsonl"
```

The collector reads power-supply values and driver bindings. It preserves
raw values because the pinned OPPO `battery.current_now` returns the
vendor gauge value without a unit conversion and can use a cached
reading during fast charge. Compare the sign and trend with the charger
connected and disconnected, then compare iOS using the same power source
and cable. ADB sideload mode has no full shell. Do not use the MP2650
debug register dump as proof of successful individual reads because its
callback ignores per-register read errors.

On November 19, 2026 at 20:14–20:20 China Standard Time, the PC USB port
was online with a reported 500 mA input limit. `battery.status` was
`Charging`, capacity rose from 0% to 1%, and `battery.voltage_now`
increased from 3.380 to 3.478 V. `battery.current_now` was negative
throughout. The bound devices were `mp2650-charger` at `1-005c` and
`bq27541-battery` at `5-0055`. Raw samples are in
`local-device/recovery-power-20261119T121359Z.jsonl`,
`local-device/recovery-power-20261119T121743Z.jsonl` and
`local-device/recovery-power-20261119T122004Z.jsonl`.

The driver dump in `local-device/recovery-charger-20261119T122237Z.json`
returned `08=16`, `09=16`, `13=3b`, `14=00` in hexadecimal. Matching
nonzero `08` and `09` values in the existing periodic Linux kernel log
corroborate charge enable and a configured 40-second watchdog under
the pinned vendor definitions. Reproducing this in iOS requires a live
MP2650 owner and the board's charge protections. A boot-time write or a
timer that feeds the watchdog independently of those protections is
insufficient.

The Recovery sample at 20:32 local time still reported the standard USB
input and a 500 mA limit. Both fast-charge flags were zero. The panel
backlight selected by TWRP already reported zero actual brightness.
The attached PC connection remains the limiting input. To measure the wall
charger, arm the same collector over full Recovery ADB. It keeps 24
samples in Recovery RAM, about five seconds apart, across the cable change.
Connect the original wall adapter and cable as soon as the ID prints.
After two minutes, reconnect the PC without rebooting and retrieve the
capture:

```powershell
$session = python -X utf8 -B tools/renoace_recovery_power.py --arm-wall
# Move the cable to the wall charger now. Move it back after two minutes.
python -X utf8 -B tools/renoace_recovery_power.py --read-wall $session --output "local-device/recovery-wall-$session.jsonl"
```

Use Recovery uptime to align USB classification, battery voltage and
temperature, and the vendor fast-charge flag when exported. The saved
Recovery kernel exposes `usb.fast_chg_type`, `battery.fast_charge` and
`usb.input_current_now`. The first two are a vendor classification and a
logo flag. Read them alongside `battery.voocchg_ing`. The last is the
MP2650 input ADC in mA on this board, and zero can indicate a read failure
or a bypassed charger stage. Compare the raw battery current and voltage
trend for evidence of actual charge. The saved Recovery includes
`nohup`. The November 20 wall captures are under `local-device/charging-291/`.
On the user's adapter the PD-enabled trace showed repeated disconnects about
5.26 s apart. With Recovery's `pd_disabled=1` the same adapter stayed attached
for 32.41 s, until the deliberate cable change. Four DCP input readings were
1868–1881 mA, with charging reported by the gauge. On this device
`sh /cache/recovery-charge.sh` reapplies the tested setting for a Recovery boot.
The backed-up TWRP does not invoke that cache script at startup. Its two
fixed ramdisk boot scripts are absent, and a successful OpenRecoveryScript
can reboot the device. The manual setting applies to the current Recovery
boot and adapter trial. See the [Recovery startup inspection](../../../out/community-pclm10/recovery-charge326/HANDOFF.md).

In Recovery the board exposes both `battery/voltage_now` and
`battery/voltage_min`. The saved gauge readings differ from the USB input
voltage measured at the same time. The source of Fastboot's voltage is
unidentified. No independent PMIC voltage sample with confirmed cell
identity and freshness under XNU has been established. See the
[board and gauge evidence](../../../out/community-pclm10/battery-voltage325/HANDOFF.md).

For intermittent charging, use the dedicated mode to collect the optional
power-supply health, suspend, timeout and notification fields. The worker also
reads the kernel ring once at the end, without clearing it, while the capture
still runs in Recovery RAM. Wait two minutes before reconnecting the PC.

```powershell
$session = python -X utf8 -B tools/renoace_recovery_power.py --arm-wall-diagnostics
# Move to the wall adapter, wait two minutes, and reconnect the PC.
python -X utf8 -B tools/renoace_recovery_power.py --read-wall-diagnostics $session --output "local-device/recovery-wall-diagnostics-$session.json"
```

The report separates sampled changes from timestamped kernel records. Use
USB presence, online state, source classification and any actual attach,
detach or APSD messages to identify the input changes. A DCP or fast-charge
classification alone does not identify the particular wall adapter. The report
keeps events between the first and last sample timestamps inclusive. Check its exit
status and oldest timestamp for missing coverage. Driver messages can also be
absent at the Recovery kernel's configured log level.

Both arm commands print the session ID before launching the worker. A launch
acknowledgment confirms spawning, while retrieval validates the samples. If
ADB loses the acknowledgment, the collector checks that same session on the
same transport. If startup remains unconfirmed, retain the printed ID and
try its matching read command after the capture window.

The pinned `oppo_charger.c:3975–4213,4954–4975` and
`oppo_charger.h:107–188` define the stop-voter and notification bits.
`battery.notify_code` is a bitmask when exported. The backed-up Recovery
kernel contains the `[OPLUS_CHG]` status format with the same six STATUS
conversions, a longer GAUGE section, and an APSD result message. The JSON
labels the interpretation as pinned-vendor because the Recovery binary
format alone does not establish identical field or bit semantics.
The 15 saved PC USB readings all reported Charging, online and 500 mA,
with battery temperature between 26.0 and 27.4 °C. They contain no observed
drop or wall transition. The saved charge-gate record shows a reboot command
acknowledgment, with Recovery entry unconfirmed.

## Matching PC USB measurements

Use [renoace_usb_power_windows.py](../../../tools/renoace_usb_power_windows.py) on an existing console capture to calculate net pack current from the signed sum and the number of valid readings. The parser treats the first battery window as having no in-capture display or association history. Later windows can be compared when the console shows that both states stayed active between reports. A snapshot transfer or a lock-screen transition can change the workload.

Stage 456 measured −21.17 mA in an associated, screen-on PC USB window. The MP2650 input readings were near the host's 500 mA SDP budget. For comparison, stage 450's awake lock-screen capture included nearly 60 compositor presents per second in repeated bursts and substantially larger net discharge. The captures establish a workload difference. They do not assign the difference to a specific daemon, display component, or power-control change.

Stage 465 captured five complete, associated screen-on windows. Each had 12 valid readings with external power present. The windows averaged −42.83, −9.33, −5.50, −14.33 and −36.08 mA. None contained a positive sample. Remaining capacity moved from 2970 to 2968 mAh across those windows. The capture can contain console backlog from before the host opened the port, so use the gauge's elapsed window rather than the host capture duration.

