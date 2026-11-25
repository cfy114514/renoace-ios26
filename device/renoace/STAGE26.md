# STAGE26 — A640 GPU 与无线接入

## 191 installed and tested on November 18, 2026

The WCN3998 selector loaded both version 21 firmware files from the phone's own backup. Controller initialization and UART.SK registration succeeded. The first native Bluetooth daemon connected and configured the line, then disconnected. Its replacement received cached `ECONNRESET`. Settings still showed a spinner. The phone booted with all 28 installer entries committed and completed a 20-second observation. Fresh HTTPS and Bing requests returned HTTP 200. The 188 image can restore the prior kernel. See `runtime191-20261118.json`.

## 178 installed; exact Wi-Fi image-selection bug bounded — 2026-11-18

Matched GPU175 BO-lifetime fix, policy177 and eleven own-device firmware files were installed over171 with kernel173/radio/CPU/bootargs unchanged. All28 entries committed;20.1s observation and fresh STATUS passed without captured panic. Policy q3/t4/b0 proves the exact process-path guard passed, but image0 is not MH_EXECUTE and fails the native UUID check;181 is fixing that incorrect image-order premise. BT patch-get still returns ENOENT after the files were installed, requiring the requested ROM suffix and VFS step to be identified. The desktop drag ended in a USB write timeout with unconfirmed release, and subsequent screenshots were black; neither visual acceptance nor performance improvement is established. Warm VM sample:6542MiB total,3.7348GiB free,582.48MiB wired. Assetsd aborted once; no new boot marker was captured. Safe171 recovery restores the original17 root payloads and disables the BT owner while retaining new firmware. Actual recovery remains untested. See `runtime178-20261118.json`; frozen descriptive provenance corrections are in `native178-provenance-correction.json`.

## 171 installed; missing BT patch file and visible constructor guard — 2026-11-18

Kernel173 and policy170 were installed, and the existing NETTEST target changed from local to bing. GPU148/wland155/launcher163/identity164 remain. Seventeen entries and20.1s observation passed without captured panic. Policy constructor executed but first compound identity guard rejected(s1/v0), so no hook is installed. BT phases1..7 returned0; patch firmware get returned2 and qbt_boot -2. Later captures proved fresh DNS/TCP, HTTPS HTTP200 and an ephemeral Bing request returning HTTP200/124688bytes; Safari displayed the Bing page. Native autojoin remains unresolved. Use paired171-to166 kernel/root recovery. See `runtime171-20261118.json`.

## 166 installed; real native startup paths reached — 2026-11-18

Kernel165, fixed launcher163 and original identity mapping164 were installed over162, preserving GPU148/wland155. Seventeen entries and20.1s observation passed without captured panic. Kernel extract received exact intended wifid env; initial ENV147 had no candidate and policy125 constructor remains unknown pending later capture. Bluetooth progressed from final zero-address refusal to real BlueTool boot; sysctl API rc0 returned actual power result2, not READY. POWER159 configuration reads all succeeded; settings are not net current or a complete charger initialization. Use paired166-to162 root/kernel/DT recovery. See `runtime166-20261118.json`.

## 162 installed; scan cancellation trial and native BT address refusal — 2026-11-18

Wland155 alone replaces the46 radio executable; kernel154, GPU148 and cache remain158. Seventeen installer entries and20-second observation passed. Settings showed startup association, but OFF/ON/manual rejoin acceptance is still in progress. Bluetooth daemon now reports missing native local address/all-zero and exits before hardware initialization. Existing chosen identity remains untouched;164 will map it only after native property/byte-order validation. Debug0xc becomes equivalent decimal12 to fit607 bytes while capturing bluetoothd instead of btctl. Use paired162-to158 root recovery; see `runtime162-20261118.json`.

## 158 installed; main charger enable observed off — 2026-11-17

Kernel154/one-shot150 and adapter152 logs were installed over149, preserving GPU148 and its requested-QoS repair. Seventeen entries and20.1s observation passed without captured panic. POWER150 read en0/pause0/batif0, all valid with rc0. Main SMB5 enable is off; net battery current, external charger operation and full charging prerequisites remain unmeasured. No BT_BOOT152 was captured despite exact adapter sweetnull selection; execution/fd2 remain unproven. Capture addition replaces net_trace64 to retain the607-byte limit. Use paired158-to149 root recovery; see `runtime158-20261117.json`.

## 149 installed; rendering worker requested QoS repaired — 2026-11-17

GPU148 and status147 were installed over145 with kernel143 unchanged. Seventeen entries and20.1s observation passed. CPU144 captured caller33/worker21, setter0, readback33/0; requested QoS mismatch and repair are now observed. Effective scheduling/core assignment and performance attribution are not established. Thirty-second held input and desktop screenshot passed; strict USB-timing display qualification remains zero, raw active reports are only a47–50 present/s trend. ENV147 returned t0/n1/present0/exact0; this does not establish spawn configuration or dyld consumption. Use paired149-to145 root recovery. See `runtime149-20261117.json`.

## 145 installed; first scoped AMFI runtime success — 2026-11-17

Kernel143, activation139 and scoped142 were installed over138; GPU/CPU frequency policy remain unchanged. Seventeen entries committed and20.1s observation completed without a captured panic. WIFI_AMFI142 returned optin1/errno0 twice. WIFI_POLICY125 constructor is still unobserved: native autojoin remains unresolved. BT worker start0 is not HCI/native READY. POWER140 reported valid raw16/149/71/8/0, not true SOC or net current. Paired145-to138 recovery restores cache/physical job/kernel/DT/args; new bootstrap is left inert. See `runtime145-20261117.json`.

## 138 installed; records reconciled — 2026-11-17

The existing flash receipt proves138 was installed on November16 local time. It changes only Metal to pipeline136, retaining kernel128, Turnip83 and134 radio/CPU/cache/bootargs. Sixteen commits and20-second observation completed. Fresh HELLO/STATUS and a desktop screenshot were obtained on November17. The prior1319-ACK drag had no qualified display windows; no throughput gain is established. Historical134 memory reports are not current138 free-memory readings. See `runtime138-20261117.json`; recovery requires the paired138-to134 root-aware image.

## 134 installed; live VM statistics and policy log capture — 2026-11-16

134 changes only the policy133 log destination and status135 executable from130.
Kernel128, GPU117, Turnip83, radio drivers, CPU policy and launchd cache remain
unchanged. The original607-byte command line was full: replace WebContent with
wifid in the existing sweetnull list, preserving the command-line limit and all
memory mappings. Sixteen installer entries committed;20 seconds of observation
and fresh USB status completed without a captured panic.

The signed135 public VM query succeeded on hardware. Two reports from the later
HOME-control capture returned6542MiB total,3.8063/3.7125GiB free, latest608.8125MiB
wired and zero compressor pages. The kernel's free count already includes
speculative pages; no cache/reclaimable counts are added again. Wired is current
locked occupancy, not a kernel allocation ceiling. These samples do not support
global RAM exhaustion as the main lag cause. Per-process footprints, allocation
failures and memory pressure synchronized with lag remain unmeasured. Public
statistics may be cached/throttled. HOME inputs were acknowledged; no new desktop
screenshot was taken. See `memory135-runtime-20261116.json`.

Normal wifid logs are now captured, but no WIFI_POLICY125 marker has appeared:
library loading and constructor status remain unknown. No autojoin fix, GPU
speedup, Bluetooth acceptance or physical charging measurement is claimed. Use
the paired134-to117 root-aware recovery to restore kernel, cache and status100;
the original117 image alone does not undo these root changes. Offline package
validation passed; physical rollback remains untested.

Evidence: `local-device/ios16-policy-134-20261115T160431Z/result.json` and
`local-device/ios16-firstboot-20261115T160434Z`; see `runtime134-20261116.json`.
VM capture: `local-device/phone-ui-20261115T160644Z`.

## 130 previously installed; Wi-Fi policy observation — 2026-11-15

130 adds only the policy125 library and wifid startup environment to117 root
files, using kernel128's updated installer. The full VFS translation unit and
entire kernel were compiled/strictly linked against the unchanged115 cache.
Standard DEVELOPMENT `strip -S` first reproduced115's installed kernel exactly,
then produced128. The private115 cache remains unchanged and read-only.

The phone committed16 files, completed20 seconds of observation with fresh USB
status, and subsequently returned a normal desktop screenshot. No panic was
captured. No policy125 line has been captured: loading and constructor status
remain unknown. Its `/dev/console` output differs from the established
`/dev/null` process tee; a narrowly scoped revision is in preparation.
No native autojoin, GPU improvement, Bluetooth or physical charging acceptance
is claimed. Use the paired root-aware117 rollback, not the original117 image.
See `runtime130-20261115.json` and `kernel-installer128/build.json`.

The resumed117 test acknowledged1313 inputs at43.70 host sends/s. Two qualified
display windows reported37.50 present calls/s, not panel FPS. Safari displayed
Bing with a lock icon; fresh network transfer was not independently established.

## Historical117; selector routing update — 2026-11-15

Only Metal changed from115. Parameterized selectors skip51 private names that
cannot match; return values and errors are preserved. Production old/new FFI
comparisons, SDK check, release build, strict link and signature checks passed.
The131 nmb exports, all imports and all non-Rust exports match83; changed Rust
mangled names are internal to the linked bundle. Kernel/Turnip/radio are unchanged.

Fifteen entries committed and20.1s observation passed without a captured panic.
All1318 input events, including the queued release, were acknowledged with zero
rejects or pending events. The screenshot visibly shows the normal desktop.
There are no qualified display windows, so no FPS or performance gain is claimed.
Use the paired115 rollback to restore root Metal; original115 alone is insufficient.
A later capture contains a new installer startup without a parent REBOOT command.
No panic was captured; the cause is unassigned and long stability is not verified.
The user subsequently reported battery depletion.
See [runtime117-20261115.json](runtime117-20261115.json) and
[unexpected-boot117-20261115.json](unexpected-boot117-20261115.json).

## 115 installed; loaded control trial passed — 2026-11-15

The only production delta is five lines reserving2049 TX bytes from normal logs
for control replies. Full ARM64 kernel link and20.1s boot observation passed.
GPU, radio, boot arguments and all15 root bootfiles are identical107.

The30s input trial acknowledged all1310 events including the queued release;
no pending events or control rejects remained. A later screenshot transferred
and visually confirmed the desktop. This does not uniquely attribute107's
rejection branch or prove physical HID delivery. No display window satisfied
the conservative timing gate, so no presentation rate or physical FPS is reported.
Selector116 has production equivalence tests and an SDK check; release build is
pending and it is not installed. See [runtime115-20261115.json](runtime115-20261115.json).

## 107 installed; overlapping samples, incomplete transport — 2026-11-15

Only the profiler executable changed from103. Fifteen entries committed; fresh
STATUS and20s observation completed without a captured panic. Startup connection
took61.3s separately. Both sampling cycles overlap the desktop workload, but
neither is a complete usable profile: cycle1 lacks a module and PC; cycle2 has
interleaved console bytes and unconfirmed child exit. No hotspot statistics or
GPU improvement are established.

The last three moves and release were unconfirmed. Read-only recovery found the
same session, last sequence1270 and four rejects. USB control admission and
individually verified PC source clues are being investigated without reflashing107.
See [runtime107-20261115.json](runtime107-20261115.json).

## 103 installed; native queries and workload alignment — 2026-11-15

Only profiler timing and the paired read-only query executable changed from99;
kernel/GPU/radio/boot arguments/jobs/cache are unchanged. Fifteen installer
entries committed and20.1s short observation passed. Request144 status and191
metric both returned native objects. Cached metric.error is POSIX1 with a
successful query transport, not yet attributed to a fresh failed autojoin run.
The initial status dates straddle clock synchronization; its huge duration is
not real elapsed wait.

The first30s drag had no profiler output. A later capture contains two raw
available-PC markers, with record/epoch/workload attribution still pending.
Same-image test104 extends one controlled workload to90s without changing the
regular30s benchmark. No GPU performance or native autojoin repair is claimed.
See [runtime103-20261115.json](runtime103-20261115.json).

## 99 installed; valid metadata, no usable PC — 2026-11-15

Only the corrected profiler executable changed from97. Fifteen entries committed,
fresh STATUS and20.1s short observation passed. The sampler reports valid identity
and image epoch,2988 records and zero available PCs. Complete raw-record validation
is pending; no controlled desktop input overlapped this capture. No CPU hotspot or
GPU performance repair is established. Kernel, GPU, radio, jobs and query77 remain
unchanged. See [runtime99-20261115.json](runtime99-20261115.json).

## 97 installed; short check and failed profiler — 2026-11-15

Fifteen installer entries committed; fresh STATUS and the default20-second
post-HELLO observation completed without a captured panic. Startup took61.2s
separately. GPU userland, radio, CPU policy and boot arguments are identical83.
The30s controlled drag completed; two qualified windows report48.30 present
calls/s with44.50 host submissions/s. This is neither physical panel FPS nor
a demonstrated performance improvement. A current screenshot confirms visible
desktop icons/text; two widgets retain waiting placeholders.

Profiler95 executed but returned `invalid_module_metadata`, zero records,
Mach return0 and errno0. Its parser rejects a zero unslid `__TEXT.vmaddr`;
both actual installed Metal/Turnip binaries legally use that value. An isolated
parser correction is in progress; the sole cause of the live failure is unproven.
See [runtime97-20261115.json](runtime97-20261115.json).

## 83 installed; quick iteration — 2026-11-15

Phone testing is authorized again.83 committed13 bootfiles and produced the
initial Canvas/WebGL markers and a visually valid desktop screenshot.
One qualified held window reports38.2 present calls/s, with43.96 host inputs/s;
this is not physical panel FPS or a proven performance improvement.
Readonly query77 now returns typed native status.

After native OFF/ON, state2 is `discover`, SET20 counters remain zero, and the
saved network is not automatically selected. Manual selection issues accepted
SET20 and successful JOIN_DONE and restores the checkmark/Wi-Fi icon.
Auto-Join is enabled and the password is saved. Post-toggle manual association
also loaded example.com HTTP in Safari. Boot-fallback HTTPS HTTP200 remains
separate from unverified post-toggle HTTPS, status-code and DHCP-lease acceptance.
See [runtime83-20261115.json](runtime83-20261115.json).

The shared observer now defaults to20 seconds **after fresh HELLO**, including
a fresh STATUS; startup enumeration retains its separate100-second deadline.
Use `--observe-seconds 300` only for explicit stability work. Completed short
observation does not establish long-term stability.83's historical300-second
capture is unchanged.

## Historical offline83 preparation — 2026-11-15

At the time of preparation, the instruction to leave the phone untouched was in effect. The last
confirmed installed image is74. No device commands, reboot or flash were issued
while preparing this candidate.

83 combines the frozen80 Metal instrumentation defaults with two upstream Mesa
RP-history ownership/reclamation fixes. The full Turnip link, re-sealed bundle,
ARM64/iOS16 ABI, signature pages and resource slots passed offline checks.
The Metal executable sections remain identical to80; only its resource-signature
binding changes when paired with the new Turnip. Deferred recording/pass creation,
writer54 and actual waits/callbacks remain intact. Ordinary counters remain.
This is not a measured GPU speedup or a physical-frame-rate result.

The package also replaces the existing Wi-Fi query executable with readonly77,
using its exact iOS16 service-type3 ABI and readonly entitlement. Its job, cache,
interval, routing, credentials and native joining policy are unchanged. Native
status receipt has not been verified. Audit81 checked seven unchanged production
functions and the paired ABI; it did not justify a speculative autojoin patch.

Only Metal, Turnip, CodeResources and the readonly query bootfiles change from74.
Kernel67, boot arguments and radio daemon remain unchanged. Both the new image
and its root-aware74 rollback passed pure offline validation with subprocesses
forbidden. The original74 image alone is not the paired recovery.
See [gpu-history83-20261115.json](gpu-history83-20261115.json) and the frozen
`out/community-pclm10/history83-release/RELEASE.json`.

80 remains a separate instrumentation-only control. BT79's corrected S3,
durably guarded initializer is compiled/signed but not installed or enabled by83.
Real GPU/frame latency, native autojoin/DHCP/Internet, Bluetooth and full Settings
acceptance remain outstanding.

## Replay74 installed; native failure evidence — 2026-11-15

Current phone is74, with unchanged GPU69 and kernel67. Thirteen installer entries
committed and the reattached control channel completed300s with eight STATUS
replies. No extra kernel restart or captured compositor crash occurred this run.
The boot BT job now invokes the signed read-only `replay-fifo-once68` command;
it does not create/rearm a journal or initialize hardware. Both physical jobs
and their launchd cache entries match; sweetnull now selects their actual names.

The last complete numeric match in the old68 replay output is seq37 BEFORE
access18, a write to SE+0x20. This bounds that access and its subsequent checkpoint; it does not prove a causal
register. Console chunking/interleaving prevents accepting this as a byte-exact
journal export. Native CWF queries visibly fail with IPC4097; the readonly77
service/entitlement candidate is built but has not been installed.

The74 OFF/ON control accepted SET19 and delivered powered0/1. After60s ON there
was no SET20 association request. The saved-profile screenshot confirms AutoJoin
was already on; private-address and automatic-IP settings were not changed.
The actual "Join This Network" control then emitted SET20/592, returned0 and
completed JOIN_DONE with error0. A checked network and Wi-Fi icon are visible,
using the saved credentials without reentry. This proves native manual
association, not DHCP, routing, DNS or Internet on this boot. Native autojoin
remains incomplete. See [wifi74-20261115.json](wifi74-20261115.json).

The pipeline75 host fix removes per-pump Windows serial reconfiguration.
An actual30s gesture now submits43.926 frames/s versus the broken pipeline71
capture's3.664/s. There are no protocol errors and release is queued, not physically
verified. One eligible display window reports37.8 present calls/s. Neither the
input ceiling nor that single window establishes GPU improvement or panel FPS.
See [runtime74-20261115.json](runtime74-20261115.json).

## Deferpass69 installed; wireless70 prepared — 2026-11-15

Deferpass69 is the current phone image. Render-pass construction joins the
owned recording FIFO; ABI descriptor conversion remains on its caller, while
runtime factory errors reach the sticky CB error/drain/commit boundary.
Commit remains synchronous after drain, with the same writer54 protocol.
Exactly two source files differ from66; actual iOS release/link/sign checks
and22 CPU cases passed. Ten installer commits and a300-second phone observer
are captured. Desktop screenshot, Canvas copy/scaled and WebGL pass.

Five full desktop windows average37.6815 present calls/s versus66's37.5345.
This does not establish a performance improvement. Encoder-create API wall
time is0.462ms/commit, but work/waits moved rather than disappearing. The
host's per-TOUCH request/ACK averages23.294ms, limiting stimulus to42.70Hz.
The pending opt-in pipelined input test must measure its own delivered cadence;
neither its rate nor present calls establishes physical panel FPS.
See [runtime69-20261115.json](runtime69-20261115.json).

Wireless70 is built but unflashed, based on69. Kernel67 keeps the five writer54
GPU inputs identical and changes only the Wi-Fi diagnostics, fixed optional
installer entries, and the verified USB-status invalidation fix. It installs
the bounded native CWF status query and a guarded BT68 FIFO-only trial; it does
not initialize native Bluetooth or prove Wi-Fi autojoin. The GPIO/MMIO values
and order are unchanged; a durable exclusive claim prevents repeating the
same BT trial after reset. It may instead stop before hardware if persistence
is unsupported; that is not a successful UART result.

Prepared forward SHA256:
`0e129078475c8b11165b171bdaa345be6b4a6d8e2f6fa21d0d48d1e3286254b6`.
Its root-aware rollback restores69's cache/btctl and disables both physical
new jobs while retaining the diagnostic kernel; physical rollback is untested.
The emergency image uses the known writer54 kernel and restores old root files,
but cannot disable unknown physical job paths and is not full cleanup.
Do not use the earlier retired unflashed packages under
`wireless70-before-metadata-fix/`.

## Defer66 installed; first runtime sample — 2026-11-15

The phone was software-rebooted to the exact target fastboot and the prepared
defer66 boot image was flashed successfully. The first CDC observer timed out
after40.5s. A separate reattached observer completed300s with ten fresh STATUS
responses, the deferred-render marker, positive backboardd compositor counts,
Canvas copy/scaled/promoted and WebGL results. Installer COMMITTED messages
were missed during the initial connection failure; they are not accepted.
One assetsd abort was captured, with no captured SpringBoard/backboardd crash
or kernel panic. This is not a clean whole-system acceptance.

The thirty-second held desktop gesture completed and its screenshot shows the
same visible layout as57, including the existing waiting widgets. Five full
windows averaged37.5345 present calls/s, versus57's29.4399, a27.5% higher single
capture. Input request rates were42.33/s and43.26/s respectively. The immediate
preflash capture had no valid active windows while the user reported a black
panel; it is not a performance baseline. Physical panel output, thermal/frequency
equality, repeatability and panel FPS remain unverified.

Two complete Metal intervals contain754 commits. Caller-side draw and encoder
end now largely measure enqueueing; runtime draw phases execute on the worker.
Their outer-minus-phase differences cannot be interpreted as missing CPU cost.
Encoder creation/drain averages8.31ms per commit and needs separate attribution.
Existing commit/writer/completion waits remain intact. Settings root was opened
and its vertical scroll was visually inspected, without changing setting values;
this is not acceptance of every Settings option.

Current evidence: [runtime66-20261115.json](runtime66-20261115.json).
Frozen creation manifests below intentionally retain their original unflashed
status. Root-aware rollback57 is prepared, but has not been physically tested.

## Defer66 offline build record — 2026-11-14

The HakiOS-inspired owned render-recording queue is implemented and built for
arm64 iOS16. Backboardd uses one bounded FIFO worker per logical queue; its
setters, draws, fences and encoder end carry owned arguments and resource
identities. Inline bytes are copied before the API returns. Admission and
worker errors share one sticky per-command-buffer error, including cleanup.
Commit drains recording before publishing writers, then uses the original
caller-side runtime commit and existing completion protocol.

Nine actual queue tests and eight bridge tests passed. The bridge tests use
real runtime types and injected CPU failure paths; they do not exercise a
successful GPU command buffer. The actual release archive, linked frontend,
signatures, dependencies and two added C exports are checked. The kernel,
Turnip, boot arguments, radio and original57 timing groups are unchanged.

The offline image is
`out/community-pclm10/ios16-gpu-defer66-from57-linux-20261114/boot-sweet.img`,
SHA256 `2c2f18a7cc49321801dc8a8b8bc25d2e8fdba0bf6712d57b3ebeb57b32a08677`.
Its ADT is15,491,844 bytes, below the16 MiB loader limit. Only the Metal
bootfile changes. The root-aware rollback to57 is prepared, SHA256
`1eb1de80d276b34c028d23efcab7097a1a1ff48223e1277e9be48fc9fab82d08`.
Both packages passed offline validation; physical rollback is untested.

The last installed image remains57. The user reports recharging; neither the
exact target fastboot nor XNU CDC was detected in the latest inventory.
No phone command, reboot or flash was sent in this offline stage.
Defer66 rendering, stability and performance remain unverified. A shorter
caller-side draw measurement would not itself establish higher frame rate.
The60 timing control is also fully built, packaged and unflashed.
See [gpu-defer66-20261114.json](gpu-defer66-20261114.json).

## Field57 installed; desktop remains slow - 2026-11-14

Only the Metal bootfile changed from writer54; fixed-size draw fields avoid
temporary heap allocations. Boot SHA256 is
`dc674d3be25d4ac249d271a529a963b16fc445e51c654c5c3e8794daf2d79618`.
The retained writer54 kernel, Turnip, frontend source, radio and CPU policy
are unchanged. Ten installer commits and initial Canvas/WebGL tests passed.
The initial observer failed to open the transient USB port; a reattached reader
captured those logs but timed out HELLO. No full300-second boot observation
is claimed. A later UI session established HELLO/STATUS, completed the held
desktop drag and produced a valid screenshot showing the desktop and Wi-Fi icon.

Five complete windows average29.44 present calls/s, not panel FPS. Two complete
MTL intervals contain583 commits: draw wall11.17ms/commit and encoder
end4.43ms/commit. Writer54 averaged28.56 present calls/s; starting page, delivered
input cadence and physical thermal/frequency state are not established equal.
No performance fix is accepted. Current-boot Internet, native Wi-Fi autojoin,
Bluetooth and writer concurrency/stress remain unverified.

Current evidence: `device/renoace/runtime57-20261114.json` and
`out/community-pclm10/desktop57-summary.json`. The matching root-aware rollback
to54 is prepared but not tested on hardware. Original54 alone does not undo
the installed57 Metal library. Timing control59 only disables frontend clocks;
Rust DrawWall stays enabled. The complete two-sided timing-off60 control is
built and packaged separately, without changing the frozen57 artifacts.

## Writer54 installed after55; performance still pending - 2026-11-14

The paired writer54 kernel, Metal frontend and Turnip are now flashed, boot
SHA256 `7afd28c9ecefa5983fc26a926a2a2a83b2b2ad502218c982277e745671028cfb`.
Ten bootfile commits and a full300-second observation passed without captured
crash/panic markers. Initial Canvas copy and scaled readbacks passed; this does
not accept writer concurrency, timeout, owner-death or cache stress on hardware.
The following30-second continuous desktop drag completed and its phone
screenshot shows the desktop and Wi-Fi icon. Five full windows average28.56
present calls/s, with draw wall11.51ms/commit and encoder end4.79ms/commit.
These are not measured panel FPS and show no performance fix. The55 CPU-sampling
probe is absent from this writer frontend, so55/54 is not a single-variable
optimization comparison. The radio, CPU policy and Bluetooth-disable state are
retained; current-boot Internet acceptance has not been repeated.

Current evidence is `device/renoace/runtime54-20261114.json`,
`local-device/ios16-gpu-writer54-20261114T135132Z/`,
`local-device/phone-ui-20261114T135928Z/` and
`out/community-pclm10/desktop-writer54-summary.json`.
Use the prepared root-aware rollback55 package to undo this installation;
flashing the original55 image alone cannot undo the changed root libraries.
Its physical rollback remains untested. The host XNU source is53 while the
shared kernel cache is writer54. Older entries below are historical snapshots.

## Perf55 installed; CPU samples available — 2026-11-14

The phone now runs perf55, boot SHA256
`135fe55ce0d1316c7c0aa5cd45ef733047547fb719a90522f227d27ce3ed2574`.
Its kernel, bootargs, radio and Turnip bytes match53; only the Metal bootfile
changed. Ten installer commits, the fresh backboardd `on=1` sampling marker,
positive thread CPU deltas, and a full300-second observation passed. No captured
crash/panic was found. The phone screenshot after a30-second held desktop drag
shows the desktop. Five complete windows average29.28 present calls/s; draw
wall11.55ms/commit and encoder end4.68ms/commit. This diagnostic demonstrates
no performance repair and these counts are not panel FPS.

CPU reads lie outside the wall bracket; positive samples and arithmetic checks
do not qualify accounting precision or probe overhead. Some CPU deltas exceed
their measured wall bracket. Keep the disabled control unflashed until a
comparison is useful; do not clamp the counters or label zero values as waiting.
Evidence: `device/renoace/runtime55-20261114.json`,
`local-device/ios16-firstboot-20261114T131917Z/`,
`local-device/phone-ui-20261114T132528Z/` and
`out/community-pclm10/desktop55-summary.json`.

Root-aware rollback53 is prepared, SHA256
`8a4b8f0b83bf1d728be49e590303a4165762d2de45bf088baf2a4a2af102f0f6`.
Its predecessor hashes match55 and its destination bodies restore53 exactly;
physical rollback is untested. Original53 boot alone cannot restore the changed
root Metal file under strict installer guards.

The matched writer54 kernel, Turnip and frontend are built/sealed and remain
unflashed. The shared kernel build cache contains writer54; host `xnu-gpu`
remains53. Wi-Fi53's real OFF/ON test failed automatic joining after60 seconds
despite a successful scan; the attempted recovery tap opened an empty Other
Network sheet, so manual native rejoin was not established. Fresh native
autojoin status and an uncapped SET20 boundary are the next diagnostics.
CPU field-byte allocation removal and native Wi-Fi diagnostics are being
implemented in isolated57/56 candidates; no fix from either is claimed.

## USB recovery53 installed; desktop still slow — 2026-11-14

The user restored target fastboot. Attempt53 was flashed to boot and rebooted;
the full300-second XNU CDC observation completed successfully. Ten bootfiles
were committed, Edge scheduler and8/8 initialized CPUs were logged, and native
HTTPS returned200 with68 bytes in365ms. No crash/panic was captured in that
window. A phone screenshot confirms the desktop and white Wi-Fi bars. No
appearance setting was changed; a later Settings screenshot has a light
background, so selected-mode persistence is not qualified. Evidence:
`local-device/ios16-wifi-network-20261114T121801Z/result.json`,
`local-device/ios16-firstboot-20261114T121803Z/` and
`device/renoace/runtime53-20261114.json`.

The matched30-second held desktop drag did not demonstrate a speedup. Five
complete display windows average27.84 present calls/s versus48's32.32; these
are not measured panel FPS. Two complete compositor intervals show11.68ms
draw wall time per commit versus10.06ms previously. These overlapping wall
timings are not CPU/GPU time or a critical-path sum. Clock/thermal state was
not independently measured, so this sample does not isolate a single change.
See `out/community-pclm10/desktop53-summary.json` and
`local-device/phone-ui-20261114T122321Z/`.

Recovery52 completed kernel compilation but failed independent review: pending
events can block halt, and restart/callback failures can leave an apparently
ACTIVE adapter with a stopped controller.52 was not packaged or flashed.
The canonical `pclm10-usb-error-recovery.patch` now contains corrected53:
stop ACKs events throughout bounded halt polling without dispatching transfers;
start confirms hardware leaves halt; failed MMIO reads are rejected; adapter
errors stay latched across write retries until full recovery succeeds.
Halt failure retains DMA storage/mapping and queued TX. Successful recovery
resets endpoint resources/event producer, advances RX generation, drops old TX,
and waits for fresh host enumeration/configuration/DTR.

The actual production-code regression passes16 controller,6 adapter and4 linked
controller/adapter cases with GCC ASan/UBSan. Original and frozen52 negative
controls fail their expected assertions. Independent review reproduced that
suite and passed9 additional Clang18 sanitizer boundary probes; see
`out/community-pclm10/agent-usb53-review/REVIEW.md`.
The broader standalone suite remains incomplete: existing HID additions mutate
the output input-event field before frame CRC/length validation, failing its
unchanged-output test. Private Linux fixtures also required a POSIX declaration
and a padding-safe sentinel copy; neither changes production code. Standalone
archive/hook checks lack the required JSON compile records in this build tree.
These limitations are not passing checks or new USB53 regressions.

Kernel53 fully compiled/linked, SHA256
`8c6d848977799ee8df1fc3aca54350d4c0ebc0d9dd83f70d6e1daf0f0cceefb8`.
Only the controller and native-adapter implementations differ from52; the
shared build cache now contains53. The initial artifact export hit a read-only
host mount after compilation/input checks passed. The same kernel was exported
without rebuilding, revalidating frozen52→53 inputs against read-only cache.
Frozen48/50/51/52 artifacts retain their bytes.

Boot53, SHA256
`7968ee5cae8c6d251e974f1f244b5816066e2b4330e925e9b646d42c3e3c9b89`,
replaces only51's kernel. ADT15,429,072 bytes, E4/P4 nodes, bootargs, ten root
bootfiles and all other logical FAT files match51. The existing rollback48
package's predecessor/body hashes match53; physical rollback remains untested.
See `out/community-pclm10/attempt53-package-validation.json`.
GPU metadata reuse, scheduler/BSS changes and PMIC power polling are retained;
53 adds no proven rendering or Wi-Fi improvement. Gauge sampling remains off.

Cold boot and subsequent CDC control/screenshot sessions work; hardware error
halt/reset, event producer reset and physical re-enumeration remain unverified.
Start/halt polls are bounded at10ms; inherited PHY settling adds
51ms while recovery holds the existing USB guard. Actual timing and interrupt
latency need measurement. Physical disconnect handling is unchanged and PHY
cold start remains unimplemented; this does not prove the cause or recovery
of the user's battery/reconnection incident. No automatic flasher is running.

### Matched writer54 candidate, offline only

The53 copy test returned transparent black early even though the destination
was red at native GPU completion and visible later. The retained IOSurface CPU
lock has no writer-completion dependency. The independent review identifies
this synchronization gap as a concrete candidate, not a proven53 regression:
`out/community-pclm10/agent-canvas53-review/REPORT.md`.
A later reload supplied no new verdict because the private loopback listener
intentionally ends after40 seconds; the original early failure is retained.

The already reviewed canonical writer protocol was replayed only on five private
XNU source files, then fully compiled/linked over53. Kernel SHA256
`96fe5299f9b46b09e470a0dc681745d07caf64e61f1d5d9e44b6e606e29ce281`,
16,272,256 bytes. Its manifest verifies no other recorded kernel input changed.
The shared build volume now contains writer54; host `xnu-gpu` remains53.
The first link selected the wrong ELF linker after a host-test PATH override;
restoring the image's default Darwin shim completed the exact candidate.
See `out/community-pclm10/kernel-linux-writer54/build.json`.
This kernel is not installed and requires matched Turnip/frontend components.
The separate performance probe retains53's ABI to measure encoding CPU versus
wall time; neither offline candidate proves faster desktop rendering.

Fresh phone-controlled Safari navigation displayed an HTTP document page and
the HTTPS Bing home page with a padlock. Radio state5 and growing RX/TX were
observed through1,623,490ms after boot. Captures have gaps, so these observations
do not establish uninterrupted long stability. Native OFF/ON automatic joining
is still under test; the Bing photo background was black and its cause remains
unqualified. See `device/renoace/wifi53-20261114.json`.

## Battery depleted; offline power package51 — 2026-11-14

The user confirmed the phone ran out of battery. Windows first reported a
descriptor failure/code43; COM9 appeared briefly but vanished before a control
session opened. The final100-second observer at
`local-device/ios16-firstboot-20261114T100545Z/` found no CDC. It is stopped:
no successful new handshake, phone reboot or flash occurred. Attempt48 remains
installed; frozen50 and the new51 remain unflashed. No automatic flash watcher
is running.

Attempt48's actual boot log reports `static fallback, 100% 4200mV external=1
charging=0`; hardware battery sampling is disabled. Its100% and power icon are
not measured battery/charging evidence. Battery Settings acceptance is blocked.
The earlier one-branch guard is superseded by canonical code in
`device/renoace/battery/`, staged by `prepare_renoace_gpu.py:apply_battery`.
Default five-second read-only PM8150B SID2 polling updates USB/plugin and charger
status independently of gauge success. SOC remains explicitly unmeasured until
a valid gauge sample; stale successful samples are retained. Termination alone
never forces100%. The initial100%/4200mV and5020mAh scale remain estimated:
this package does not fix real SOC, capacity, health or critical shutdown.

GPIO transport restores pin state and restricts writes to OEM read selectors;
the gauge chooses its register table by runtime device ID, uses the dual-cell
max/min query, and propagates required and optional read failures separately.
Native ASan/UBSan checks passed13 transport,59 protocol and15 production-poll
scenarios; the false-measurement negative control fails its intended assertion.
These are87 mock scenarios, not IOKit lifecycle or hardware acceptance.
Fixed original vendor source, current-sign evidence and remaining limits are
recorded in `battery/SOURCE-NOTES.md`.

Kernel51 completed a full compile/link, SHA256
`d32bd7cf6e86e4e80efe04cc25509cd8a3a7b39a0cbb354f2e55fe4dd322359e`.
Its manifest newly tracks battery/SPMI and unchanged DWC3 inputs; existing
GPU ABI, E4/P4 policy, clocks and WLAN sources match50. The shared build cache
then contained51; it has since advanced to53 as recorded above. Frozen48/50
artifacts retain their earlier bytes.

Prepared boot51, SHA256
`26e1b4e997acef163270f251b405e57c5b19c9831f465b46ff6d2814f24a5d88`,
replaces only the kernel in frozen50's FAT payload. Its ADT, bootargs and all
other logical FAT files are byte-identical to50; ADT is15,429,072 bytes, below
the16MiB loader bound. Gauge sampling stays off: `sweetbattery=1` is absent.
The SDP/CDP diagnostic gate is not VOOC permission or proof of bus ownership.
Temperature plausibility, current polarity and actual measurements remain
unqualified.

The root-file-aware rollback package restores48 kernel/ADT/file bytes while
accepting50/51 bootfile predecessor hashes; SHA256
`016d14625e68ad34d722ccb850a7417ba31bea65359fff9e861386bf1b252677`.
Its installer behavior and recovered UI remain untested on the phone.
Both packages were reopened and validated against frozen inputs; no device
command was sent. The first packaging attempt exposed pyfatfs1.1.0's existing
truncate-chain defect only in a copied output; the recipe now removes/recreates
the replaced FAT file and verifies every logical file. The failed copy is
retained with a `failed-fat-overwrite` suffix.

## Installed attempt48 — 2026-11-14

Boot `5fd895b9ec959c244f94f7bd28ead39801529172939040fcccc6f29c5c49e911`
is installed. The current observer is
`local-device/ios16-firstboot-20261114T084811Z/`; its300.1-second observation
recorded ten committed files, native HTTPS200 and six-phase draw output.
No SpringBoard/backboardd crash or panic was captured. There were two other
process crashes, syncdefaultsd and assetsd, represented by nine diagnostic lines;
their causes remain under investigation.

Upstream review on 2026-11-14 produced a matched, **unflashed attempt50**:
the sheng-derived E/P preference adapted to XNU8796, paired E4/P4 boot ADT,
the missing flame0124 current-BSS retention, and signed bind-metadata reuse.
Kernel49 and kernel50 both completed full builds; the final boot package
passed read-only kernel/FAT/ADT/bootfile checks. The phone remains on48.
The host subsequently lost both XNU CDC and target fastboot; no reboot or
flash was sent during this continuation. The cause of disconnection is unknown.
See [upstream comparison](upstream-comparison-20261114.json) for exact artifacts,
source pins, exclusions and recovery. Performance remains unverified for50.

Native Wi-Fi on48 now reuses its saved password after explicit selection
following OFF/ON. Auto-Join is visibly enabled, but a controlled50-second
power-on window did not automatically join. The later network detail page
showed automatic DHCP, address and gateway. Safari's existing local page
visually displayed all three red Canvas2D cases, cyan promoted2D, PNG, SVG
and green WebGL. The fresh external-navigation test was interrupted by the
USB loss and remains incomplete. Evidence is in
[Wi-Fi power](wifi-power-20261114.json) and the current network record.

Kernel48 compiled from its exact cached predecessor:
`bda3adec65cf029ca512530e5af2d8fcc3eef5cd1868542ada8224e6a5b2d0bd`.
Its only changed inputs are Wi-Fi power-off forwarding, upstream KeyStore
wrap/unwrap compatibility and read-only OSM diagnostics; the CPU policy is unchanged.
The installed GPU draw-phase plugin is
`21c51cfbb3db32a854d5b29b4dafca38835d6b4a1e80588766915da4e20d137d`;
its Turnip and boot arguments match47. KeyStore compatibility is experimental
and provides no SEP protection.

The30-second held desktop drag at `local-device/phone-ui-20261114T085330Z/`
ended on a visibly confirmed desktop with a Wi-Fi icon. Five complete display
windows averaged32.321 present calls/s, compared with47's33.203; no improvement
is demonstrated. The two complete draw-phase intervals cover649 commits and
47051 draws. Outer draw wall time is10.056ms/commit; prepare2.051,
instantiate2.221, state0.898, bind1.552, record1.719, retain1.290ms/commit,
with0.324ms/commit outside the six runtime phases. These are accumulated call
wall times, not CPU/GPU time or scanout FPS. Clock/thermal state and enabled
timing perturbation are not independently measured. Automatic native joining
after power-on, credential persistence across reboots, sustained60fps and full
Settings coverage remain pending.

The fast four-event bottom-edge Home flick returned from the previously observed
App Switcher to a visibly confirmed desktop at
`local-device/phone-ui-20261114T083625Z/phone.png`; ACK time was about85ms.
This accepts one transition, not all navigation or lock states. The helper keeps
navigation outside performance gesture counters. All five old agents checkpointed
and closed; their three active successors were explicitly created with
`auto/gpt-6.1-sol` as requested. Their work remains local and uncommitted.

## Installed attempt47 — 2026-11-14

Boot `687e3ce898ff5eb10ffba813da29a85f907441c2f774d338eb6278ff2fc3ea0b`
changes only Metal executable to
`00611d834ee9ba4f4b895b42b4201a0a5898363a8286f88cad1c5e58dd6749d4`.
The five-line runtime fast path skips empty resource-table retain memo locking;
nonempty resources, kernel, Turnip, Wi-Fi and boot arguments match attempt46.
A 300.1-second boot committed ten files, completed native HTTPS200, and captured
no identified fault. Evidence: `local-device/ios16-firstboot-20261114T073248Z/`.

The desktop was visually confirmed at
`local-device/phone-ui-20261114T074128Z/phone.png`. The subsequent 30-second
held drag at `local-device/phone-ui-20261114T074402Z/` averaged33.203 present
calls/s across five complete windows (46:34.96), with40.96 input requests/s.
Draw wall time was9.889ms/commit (46:9.327). This is **no demonstrated speedup**;
there is only one accepted sample per build and no measured physical clock or
thermal state. Present counts are not scanout FPS. The earlier47 capture at
073842Z was rejected: the Home consumer key had not returned to the desktop and
active compositor commits were zero. Native bottom-edge navigation did return
correctly. Runtime phase profiling and CPU policy analysis are the next steps.
Rollback is the installed46 image; native Settings rejoin and full coverage
remain pending. Appearance settings were not modified; persistence is not established. Bluetooth remains off.

## Installed attempt46 — 2026-11-14

Boot image `c84e9cdb53fbe8289b0c0ce819517d3b5d18c4b9a137f0890dcdc351fa12351b`
contains kernel `3d6ece258ff5c31cc023d1ea180fcc1eaa7c81cd5adaffbcb5843f64a3088aec`
and GPU frontend `8329904b1ab72733144913885c40b9d17b4269b89efc931cf29565142bf308a9`.
The kernel writes the IOSurface plane stride at +0x10, matching the actual
iOS16 client getter; the frontend imports both color and alpha planes.
Compositor phase wall timers and read-only radio recovery diagnostics are included.

The 300.1-second boot committed ten files, completed native HTTPS 200 and
captured no crash or panic. Eight b3a8 imports across WebKit.GPU and backboardd
now succeed with pitch 2944 and alpha offset/pitch 391552/768. Browser scaling
still produced `canvas2d-scaled-bad`. The subsequent phone screenshot
`local-device/phone-ui-20261114T063406Z/phone.png` confirms raw/scaled/promoted
Canvas layers and borders, PNG and WebGL are visible, with a three-bar Wi-Fi
icon. This later image does not resolve the earlier synchronous edge-readback
failure. A real Safari Bing homepage screenshot at
`local-device/phone-ui-20261114T064937Z/phone.png` shows the HTTPS lock,
background photograph, text and search box. The 30-second held desktop drag
at `local-device/phone-ui-20261114T064316Z/` recorded five complete windows
of 32.4, 35.4, 36.2, 35.4 and 35.4 present calls/s with about 40.59 input
requests/s; these are not scanout acknowledgments or a 60fps acceptance.

Control Center disconnect was visibly confirmed at
`local-device/phone-ui-20261114T070514Z/phone.png`; re-enable was visibly
confirmed blue at `local-device/phone-ui-20261114T071342Z/phone.png`.
The radio resumed scanning but remained unassociated. No native ASSOCIATE
request was captured in the re-enable observation. Native saved-network
ownership still requires testing; this is not yet a proven radio rejoin fault.
Evidence: `local-device/ios16-firstboot-20261114T062840Z/`.
Rollback: `out/community-pclm10/ios16-wifi-auto-45-linux-20261114/boot-sweet.img`.

Attempt45 had a verified three-bar Wi-Fi icon and connected-state records
through radio 751607ms during a 120-second passive capture. Its complete
five-second held-drag window recorded 34.6 present calls/s with about 40.51
input requests/s; this is not confirmed scanout FPS or long-term Wi-Fi stability.
The user's manually selected dark appearance remains an intentional setting.

## Historical attempt44 — 2026-11-14

Attempt44 boot image `b82f1d22b0ecbf16a04a91e2cf3b289f21d8f5a8be2ce176faa9325f5bbe5d06`
retains the attempt43 kernel and installs the joint BSS-before-link / Canvas
probe wland and bounded Canvas / K-E timing frontend. Its 300-second boot
committed ten files and completed native HTTPS 200, DHCP and DNS. An assetsd
SIGABRT was observed; its cause is unresolved.

Canvas original/scaled/promoted readbacks and distinct blue/red/cyan texture
uploads pass, but the actual screenshot still lacks those Canvas regions;
PNG mirror and WebGL are visible. Pixel readback does not establish display
completion. Evidence: `local-device/phone-ui-20261114T053753Z/`.

The continuous desktop capture in `local-device/phone-ui-20261114T054354Z/`
uses corrected host pacing, so it is not a controlled comparison with attempt43.
Its buffered console records beacon loss at radio time 538897ms and state 0
through 722400ms without an observed rejoin. The final screenshot has no Wi-Fi
indicator. Automatic recovery and sustained networking remain unresolved.

## Desktop pacing and Settings regression — 2026-11-14

Attempt43 introduced kernel
`51ea07a9e3d51750eed20b9ae30238518e3cd5424e2dfdeb60096958384a9317`.
It reuses a bounded present-record buffer instead of allocating while holding
the framebuffer lock each frame, and synchronizes the screenshot pitch with
GPU scanout. A 300-second boot retained native HTTPS 200 and GPU presentation.
The actual screenshot is intact at 1080x2400. Twelve desktop gestures produced
35.4 and 34.8 present calls/s in two complete five-second windows; scanout/60fps
acceptance remains open. These windows include gaps between gestures, so their
present-call averages are not active-animation FPS. The user confirmed manually
changing appearance; the appearance persistence experiment is uncontrolled and
its earlier reset conclusion is withdrawn. The direction and timing of manual
changes are unknown. This comparison does not isolate the performance effect.
Runtime evidence:
`local-device/phone-ui-20261114T051402Z/evaluation.json`.

The attempt42 Bold Text case observed a persistence failure: enabling changed the visible
font, but navigating back and reopening Display & Brightness reset the switch
without an off command. Captured navigation remained responsive. It is recorded
as failed in `settings-tests.json`; the cause and possible concurrent user input
still require a controlled retest.

Attempt41 was installed and observed for 300 seconds. It fixes the zero vsync
period and timer drift, and requests stock OSM table entries capped at 1800MHz.
The actual requests/readbacks are 1785MHz for A55 and 1708MHz for A76/prime;
physical frequency is not independently measured. Two mixed swipe windows
contained 182 and 163 present calls over about five seconds. These are not
scanout acknowledgments or a controlled before/after 60fps acceptance.
No crash marker was observed. Native HTTPS returned 200/69 bytes.
See `gpu-performance-20261114.json`, `desktop_performance_attempts.41`.

The subsequent attempt42 retains attempt41's display and CPU implementation,
all attempt39 GPU/radio bootfiles, and adds opt-in USB touch/Home control.
Its boot argument replaces the high-frequency `sweetsample=wland` diagnostic
with `pclm10uitest=1`. Boot partition only; rollback41 remains available.
The current install and observation state is in `wifi-network-20261114.json`.

The Settings request is tracked in `settings-tests.json` and `ui/README.md`.
The extracted release contains 663 candidate control rows across 102 static
specifier files; 42 priority cases specify actual functional checks. Neither
count establishes complete dynamic UI coverage. The new parser/state sanitizer
test checks bounds, session/replay rejection and stuck-input release. Hardware
input, individual option effects, restoration and reboot persistence require
separate phone evidence.

## Current browser GPU and automatic Wi-Fi — 2026-11-14 China time

The latest completed installation and observation are recorded in
[wifi-network-20261114.json](wifi-network-20261114.json). Diagnostic attempts
after the checkpoints below do not imply additional display acceptance.

Attempt 37 repeated the four native image readbacks without first polling the
source pixels; all passed. Forty bounded samples of Safari's actual red/cyan/green
canvas surfaces and backboardd's green import kept seed 0, including after GPU
pixel changes. This is a cache-invalidation lead, not yet an accepted cause.
Evidence: `local-device/ios16-firstboot-20261114T032937Z/`.

Attempt 36 retested external Bing with the functional WebGL stack. The separate
native request obtained HTTP 200 and 139,528 bytes from `cn.bing.com`, but the phone
snapshot shows Safari's correct HTTPS address and a black content area. It does
not pass complex-site rendering. Live radio counters remained active past
511 seconds; long-term stability and the earlier beacon-loss/rejoin case remain
unaccepted. Snapshot:
`local-device/wifi-live-20261114T032248Z/phone-stride-decoded.png`.

Documented loopback checkpoint, attempt 35:
`ios16-wifi-auto-35-linux-20261114/boot-sweet.img`,
SHA-256 `ff663246cf6e3a3843b9adcc0677279991ba29a264315b2fea657ab4106c4349`.
Its ten files committed and 300-second observation completed; Wi-Fi automatic
association and native HTTPS passed again. No process crash was recorded.
Console loss was reported, so this is not proof of uninterrupted stability.
Matching idle recovery:
`6afb9aeefb46a282b8163ea652e9a795dd9974909ebe3b54bdc2bd9ffa4772ba`.
Evidence: `local-device/ios16-firstboot-20261114T030514Z/`.

Attempts 32–35 retain the functional WebGL frontend with bounded 240×80 surface
sampling. Safari's GPU process writes the correct red, cyan and green pixels.
Attempt 34's phone snapshot shows the WebGL canvas and PNG mirror, while both
the original and CSS-promoted Canvas2D remain blank. Limited backboardd sampling
captured the green WebGL surface; it does not cover every composition path.
Attempt 35 additionally passed the explicit native CoreGraphics image probe:
source, CPU bitmap, same-format/same-size IOSurface destination and image-reference
readbacks all returned `ffff0000`, result 0. This does not test scaled/wide-color
destinations or cross-process image transfer. Actual graphics backend selection
must be assessed separately from pixel correctness.

Visually verified WebGL baseline, attempt 31:
`ios16-wifi-auto-31-linux-20261114/boot-sweet.img`,
SHA-256 `5be51efd6b1fa013ad17af75eff1f3f85d171c1edccbe170070c1eed5a85b53f`.
Its ten files committed and 300-second observation completed. The accepted
`fd92c770...` kernel and 499.2MHz request remain. Matching idle recovery:
`ccdd7e927ebfb4359ef9d13d1eb992be865dfdc858c4cb87a35166a8a0a7ff99`.
Evidence: `local-device/ios16-firstboot-20261114T015207Z/`.
Bluetooth remains disabled. This is an explicit loopback diagnostic boot.

Safari compiled and executed the local WebGL vertex/fragment shaders, drew a
triangle, read the exact expected green pixel and reported GL_NO_ERROR. Metal EGL
1.5 initialization, separate clear/readback, Canvas2D readback and PNG onload also
passed. The Wi-Fi association, DHCP/default route, DNS/TCP and HTTPS path worked
again (HTTP 200, 68 bytes, 367ms). No process crash or refused command buffer was
logged in this 300-second observation. The phone snapshot at
`local-device/wifi-live-20261114T015806Z/phone-stride-decoded.png` confirms the
WebGL green rectangle is displayed. Original Canvas2D remains blank while its PNG
mirror is visible. Long-term stability is unverified; callback timing is not FPS.

The fixes are in the canonical GPU preparer; pinned reference sources remain
unchanged. Safari's real experimental preferences use its native SafariCore
container and persist across reboot. The iOS16 ANGLE availability gate queries
legacy feature set 4: this one answer delegates to the existing modern Apple3
family answer. Other legacy feature sets remain refused and existing family
waivers remain; this does not establish full Apple-family conformance.

Attempt 29 reached a live WebGL context, then crashed WebKit's GPU process on the
missing fragment-sampler LOD overload. Attempt 30 added actual clamped sampler
variants for vertex/fragment/compute bindings, preserving filters and the original
descriptor. The last clamp pair is cached; command buffers retain bound variants.
The crash disappeared, but the runtime rejected missing multisample depth resolve
textures. Attempt 31 now forwards color/depth/stencil resolve targets,
subresources and resolve filters through a matching frontend/Rust entry point.
The original render-pass C ABI is preserved. Both languages assert the additional
layout; descriptor and resolve-binding/ownership fixtures passed. The signed
frontend is `9f684617d67a07974113ad4b213371e615e4bb64a58316f0459b702d42abbd2b`.
All 41 modified files in the pinned build-volume sources matched their locked
hashes. The dependency lock was reused; no upstream checkout was changed.

PosterBoard trapped once on attempt 29; its cause is not established. No repeat
was observed during attempts 30 or 31. Attempt 30's screenshot
`local-device/wifi-live-20261114T014728Z/phone-stride-decoded.png` shows DOM/SVG
and the PNG mirror, with original Canvas2D and WebGL layers blank. Attempt 31's screenshot now separately confirms WebGL display; original Canvas2D
still has the same blank layer.
Gray Wi-Fi bars, complete CoreImage, complex sites and sustained frame rate remain
open. Earlier checkpoints below are historical.

The inherited iOS16 source compiler returned `_MTLLibrary` and
`_MTLFunctionInternal` on attempt 22. Those functions cannot be passed directly to
the bridge's pipeline factory. The frontend now retains the genuine source
library and imports each requested function's actual `bitcodeData` into the
existing AIR decoder; constants still use the existing specialization path.
On attempt 24 the phone returned `NBLibrary` and `NBFunction`, created a compute
pipeline, executed four writes and read all four expected values back. Sync
invalid source, async valid source and async invalid source callbacks passed.
WebGL, complete CoreImage support and sustained frame rate remain unverified.

The local browser reports a lost WebGL context (`isContextLost=true`,
`getError=37442`) before any usable shader object exists. Direct Canvas2D pixel
readback succeeds, while its visible layer is blank. Attempt 22's phone snapshot
`local-device/wifi-live-20261113T230601Z/phone-stride-decoded.png` shows the same
canvas converted into a PNG rendering correctly. SVG also renders correctly
after fixing our malformed gradient fixture. The 60 callbacks on attempt 24 took
1213ms; callback timing is not displayed FPS. Giving WebContent a Metal default
on attempt 21 did not fix the context and no WebContent device-open was observed.

Attempts 22 and 23 reached TLS with epoch 98 (1970), causing certificate failures.
A bounded NTP bootstrap now runs in the existing network child when the clock is
unusable, including normal startup without browser diagnostics. Fourteen native
sanitizer fixture cases cover matching originate timestamps, protocol/stratum,
truncation, old/era timestamps, errors, and preserving an already valid clock.
Attempt 24 had usable UTC and real phone HTTPS HTTP 200. A bootstrap setter log
was not captured, so this boot does not prove which clock updater set UTC.
TLS verification remains active. NTP era unfolding beyond February 2036 remains
an explicit limitation.

Attempt 18 had a native wifid SIGBUS. No wifid crash was observed in the 300-second
captures of attempts 20 through 25; long-term stability is not established.

Attempt 17 restored browser GPU access and tested Baidu. The real phone screenshot
`local-device/wifi-live-20261113T213855Z/phone-stride-decoded.png` visibly shows
the Baidu logo, search box and image. An unresolved Safari invalid-URL alert
overlays it, so full browser usability is not accepted. The actual extended-XR10
getter returned zero in backboardd, SpringBoard and WebKit.GPU, while WebKit
still created formats 55, 550 and 554 and rendered this content. Disabling the
advertised capability does not prohibit offscreen XR formats; the earlier
format hypothesis alone does not explain black Bing content.

Attempts 12–14 left Bing's content near black. Attempt 14's actual screenshot
is `local-device/wifi-live-20261113T205646Z/phone-stride-decoded.png`.
The separate phone NSURLSession request retrieved Bing HTML with HTTP 200;
that does not verify Safari's DOM, scripts, or subresources. Delaying browser
activation until after clock/network tests did not fix the black page.

Attempt 15 removed the upstream forced XR10 answer for the four default
compositor/browser clients. The actual WebKit pipeline still used format 554
(BGR10_XR); this change did not eliminate extended formats. Its ten files
committed and 300-second observation completed. Its late screenshot handshake
failed, so there is no attempt-15 screenshot. A subsequent authenticated reboot
was acknowledged; the phone was not assumed dead from that handshake failure.

Attempt 16 temporarily denied Metal only to `com.apple.WebKit.GPU`, keeping
the desktop GPU active. Automatic Wi-Fi and HTTPS passed again, but
`local-device/wifi-live-20261113T212851Z/phone-stride-decoded.png` still shows
black Bing content. A usable CPU fallback was not demonstrated; this comparison
does not isolate the black-page cause. The temporary browser denial was
removed by attempt 17.

Attempt 10 fixed Safari's black content by giving `MobileSafari` and
`com.apple.WebKit.GPU` soft default Metal access. Existing negative allowlist
entries still override these browser defaults; no wildcard was enabled.
The real WebKit GPU process acquired the A640 and completed its commands.
The phone snapshot in `local-device/wifi-live-20261113T194447Z/` visibly shows
Apple's HTTPS test page with **Success** text. The gray Wi-Fi signal indicator
remains a separate status-display issue.

WLAN now starts with `wland up 0`, once per phone boot. An additional startup
of the unchanged attempt-10 image, without flashing, automatically associated,
obtained DHCP and passed HTTPS again. Attempt 11 also automatically connected.
The old experiment latch is no longer used for ordinary WLAN startup.
Private credentials remain at the fixed root/0600 path.

Attempt 11 changed only `sweetgpufreq=1` to the existing default table level
`sweetgpufreq=4`. The GMU acknowledged the 499MHz vote. In cached Apple-page
startup samples, WebKit commit-to-callback mean fell from 68635us to 37996us.
The two samples have five and four commands respectively, and are not an FPS
benchmark. Browser pipeline creation peaked at 216ms on its first use and
5ms on the subsequent cached boots. Timers for these rows use monotonic
`CLOCK_UPTIME_RAW`; the separate device-open wall-clock log is unsuitable
across the initial network clock correction.
See [gpu-performance-20261114.json](gpu-performance-20261114.json).

Normal networking no longer has to activate Safari: the child diagnostics
require `PCLM10_NETTEST` in the job environment. The current test job sets
`local`; `bing` selects Bing and `apple` selects the small success page. Missing diagnostics leave
DHCP configuration and radio polling active without launching browser tests.
The actual C scheduler and URL selector passed sanitizer tests; the updated
iOS16 executable and its original four launch entitlements were verified.
Stable 60fps, long stress, complete CoreImage/filter support and elimination
of every CPU fallback remain unverified.

## Previous Wi-Fi Internet and Safari diagnostic — attempt 09

Current image: `ios16-wifi-once-09-linux-20261114/boot-sweet.img`,
SHA-256 `28f215cff4bcf2f35508b8d5b336539bc6ee073e945a2fda6d4fc45e138d11be`.
Its ten installer entries committed on hardware. It keeps the accepted GPU/RAM
configuration and all 52 own-device firmware files, with Bluetooth autostart off.
Kernel SHA-256 is
`fd92c770d8f65bae5c04d35aa6d72ed18c0334174a3e632bd82fe55179aff506`;
ADT is 15387232 bytes, with 596 UTF-8 bytes of boot arguments. The matching
idle recovery SHA-256 is
`1ec363876ca1b526ea584e174f6f2f6a897ddc7900e38072f4a4244712a3f404`.
That recovery removes the WLAN task and restores the previous GPU frontend.
Current evidence: `local-device/ios16-firstboot-20261113T192403Z/`.

Attempt 09 automatically joined through the upstream `wlan.conf` path, using
the explicitly authorized current PC WLAN credentials after matching its SSID
to the phone's previous successful association. The private file is installed
at the fixed `/private/var/local/wlan.conf` destination with mode 0600. No
password or credential digest is stored in this record. Native DHCP obtained
192.168.31.109 and the 192.168.31.1 default route, followed by DNS in 32ms and
HTTPS HTTP 200 with the expected 69-byte body in 425ms. This proves automatic
association within this fresh diagnostic boot, not persistent networking
across ordinary reboots. Safari visual page acceptance remains pending.

The launch child now runs before DHCP so a locked phone does not prevent the
first activation request. Attempt 07's phone snapshot confirms that the URL
reached unlocked Safari, although its page remained black without association.
The scheduler also handles `ECHILD`: upstream wland ignores SIGCHLD, so children
can be automatically reaped without an available exit status. The actual
attempt-09 log shows both child phases advancing; native sanitizer tests cover
that path and bounded failure of each spawn phase.

The GPU frontend now exposes its existing CPU/driver/cache timing counters
every ten seconds. Early backboardd samples show pipeline construction up to
82ms, a surface-cache maintenance call up to 16790us, and commit-to-callback
up to 57ms. These are individual operation timings, not measured display FPS
or completed performance optimization. Shader cache hits and zero Vulkan
pipeline creation failures were observed.

Attempt 08 was refused before any root file writes with EINVAL: its added
configuration entry shifted the installer's fixed group indices, and the
package carried only part of the required GPU group. The configuration now
occupies a non-shifting slot outside the firmware group; a native C test
exercises the actual group guards with configuration, radio, GPU and probe
combinations. Attempt 09 carries the complete GPU group within the 16MiB ADT
and 48MiB expansion limits. Its kernel rebuild changed only that installation
policy, preserving GPU, networking privilege and memory driver sources.

The preceding attempt 05 completed real DHCP, default route, DNS, TCP and
NSURLSession HTTPS on the phone: `apple.com` resolved in 37ms, TCP port 80
connected in 62ms, and Apple's HTTPS success page returned HTTP 200 with the
expected 69-byte body in 323ms. SystemConfiguration's global/interface/service
IPv4 and DNS records were read back. The measured clock was correct, so no
speculative clock change was applied. Its 300.1-second boot observation is
`local-device/ios16-firstboot-20261113T183340Z/`; hash-bound outcomes, program
and image identities are in [wifi-network-20261114.json](wifi-network-20261114.json).

The native network fix narrowly grants socket-delegate and validated-resolver
privileges to platform processes with the exact boolean entitlement in their
validated main executable signature. No general privilege bypass was added.
The real production policy and nonblocking probe scheduler passed native
ASan/UBSan tests; the updated XNU kernel and iOS16 userland both built.
Attempt 04's first contiguous DMA pool allocation failed; bounded allocation
retry was added and tested, and attempt 05 initialized successfully.

FrontBoard reported Safari activation success on attempt 05, but phone snapshots
still showed the previous Bing URL selected in the address editor. This did not
prove navigation, despite the separate HTTPS success. The Wi-Fi icon remained
gray. The screenshot provider still captures at 4320 bytes per row while GPU
presentation uses 4352; documented pixel reinterpretation repairs row alignment
without interpolation but cannot recover the missing bottom 18 rows.

Attempt 09 is guarded by `/var/local/wland.once.wifi-20261114-09`.
An ordinary reboot skips WLAN initialization after this diagnostic attempt.
Networking across ordinary reboots remains unverified. There was no root,
GPT, calibration or public firmware upload.

## Previous Wi-Fi DHCP attempt — 2026-11-14 China time

Current image: `ios16-wifi-once-03-linux-20261114/boot-sweet.img`,
SHA-256 `73fbad6959167023436566318257a7594e7894998ff1fca1a9741448e439ceba`.
It keeps kernel `79917a74292991bbe12a16f233127de183c85c9b4a8ece42b60d70ebd4d5c2ae`,
the existing GPU and RAM configuration, own-device firmware and MAC addresses.
ADT is 2014436 bytes and boot arguments are 596 UTF-8 bytes.
Five bootfile entries committed; root, GPT and calibration were not reflashed.
Evidence: `local-device/ios16-wifi-dhcp-20261113T174905Z/` and
`local-device/ios16-firstboot-20261113T174908Z/`.

Attempt 01 established native en0, returned scan results and completed a WPA2
association, but no outbound frames or DHCP lease were observed; the user
confirmed that the network connected without an IP address. Its outcome is
recorded in `wifi-association-20261114.json`.

Attempt 02 installed the DHCP helper but reset while servicing modem RMTFS,
before the helper ran. The log showed reuse of a cached buffer from a previous
phone boot. The old cache compared only `kern.boottime`, which repeats when this
port resets its clock. The preparer now keys RMTFS buffers by
`kern.bootsessionuuid`, rejects legacy records and invalid physical addresses,
and refuses caching without a valid session identity. The native sanitizer test
covers same-session reuse, new-session allocation, old timestamps, invalid
alignment/range and identity failure. Attempt 03 performed a fresh allocation
and successful hyp_assign, then passed the RMTFS stage and initialized WLAN.
This supports the stale-buffer diagnosis; it does not identify the earlier
reset's exact exception or reset mechanism.

The new wland (`235776` bytes, SHA-256
`8d5fddd3ada48f73cfeae37676d22b79544d7d0627bc9fb1d79c1adadb455585`)
also configures native en0 through SystemConfiguration after the radio HELLO.
Its first nonblocking preferences lock was busy; the bounded retry succeeded.
The actual log reports `existing services=0 en0=missing`, followed by successful
DHCP preferences commit, apply and synchronized readback. Configuration is
limited to en0 and its membership in the current network set.
The configuration was present at the end of this boot observation; a later
live capture verified association, DHCP address and default route.
The completed 300.1-second observation returned 519 successful scan results,
with one SpringBoard execution and no SpringBoard or wland crash. No association
was requested during this observation. The hash-bound record is
`wifi-dhcp-20261114.json`. Its later DHCP evidence is
`local-device/wifi-live-20261113T175849Z/console.bin`; the successful screenshot
is from `wifi-live-20261113T180030Z`. Internet remained unverified on attempt 03.

Attempt 03 was guarded by `/var/local/wland.once.wifi-20261114-03`.
An ordinary reboot of this diagnostic image skips WLAN hardware initialization;
automatic networking across boots is not yet delivered. Bluetooth remains
disabled. Its SHA-matched task-removal image is
`ios16-wifi-idle-03-linux-20261114/boot-sweet.img`,
SHA-256 `2358acaa10f404cf6a519828dd73a6b4c6bddb5355cc00b42b8d561f8f4c0385`.

## Previous radio bootloop recovery — 2026-11-14 China time

Previous image: `ios16-radio-idle-linux-20261114/boot-sweet.img`,
SHA-256 `0c7902ee74fadd5db951a4b935bd81448f53e6481a0152d5c61a79539f6d30f6`.
Kernel: `79917a74292991bbe12a16f233127de183c85c9b4a8ece42b60d70ebd4d5c2ae`;
ADT 1778144 bytes, boot arguments 589 UTF-8 bytes. It keeps the accepted GPU
frontend, display path and memory configuration, with the fixed-path firmware
installer added to the kernel. No root volume, GPT or calibration reflash.

All 52 own-device firmware files installed across three bounded boot stages.
The 30810176-byte `modem.b24` is stored as three fixed pieces and reassembled
by the bounded userland loader; its reconstructed SHA matches the source.
Stage commit evidence is in `local-device/radio-firmware-chain-20261114/`
and `local-device/ios16-firstboot-20261113T165321Z/`. Stage 02 committed 46
entries, including the updated radio programs, then began automatic
`btctl initialize`. That boot and a subsequent boot both lost USB immediately
after `PCLM10 UART: initializing FIFO registers`, at approximately 50 seconds.
The user confirmed the resulting boot loop. No panic text was captured, so
the failing MMIO access and reset mechanism remain unknown.

The recovery uses the actual stage-02 SHA predecessors. It removes the
Bluetooth task from the launchd cache (531 to 530 jobs) and disables its
independent plist. Four installer entries committed; btctl and the original
cache backup already matched and were retained. Installed firmware, GPU
libraries, settings and calibration remain in place. Restoring an older boot
image alone would leave the failing task on the root filesystem.

The radio bootfile preparer now defaults to `Disabled=True, RunAtLoad=False`;
its regression test checks both. `LaunchOnlyOnce` is insufficient to prevent
a new initialization attempt after each reboot. Neither radio autostarts.
The recovery observation is in `local-device/ios16-firstboot-20261113T170958Z/`;
the hash-bound outcome and verification limits are recorded in
`radio-bootloop-20261114.json`. UART RX, controller power, HCI responses,
Wi-Fi association and native Bluetooth remain unverified.

## Previous bold-text crash recovery — 2026-11-14 China time

Previous image: `ios16-gpu-bundle-bold-stitch-linux-20261114/boot-sweet.img`,
SHA-256 `2b38d73eca45f27dbcc9df5956876231b02059af71f9eb523a9b56a502cf6835`.
It keeps kernel `4244d997a36b8c2e6c669724b1caeb05766a73211e6a374776c49c9f28ab619b`.
Evidence: `local-device/ios16-firstboot-20261113T160548Z`; the directory uses UTC,
which corresponds to November 14 in China. Nine installation entries committed.

Enabling Bold Text exposed a SpringBoard crash loop on
`-[NativeBridgeMetalDevice sharedMemorySize]`. The frontend now answers from
`NSProcessInfo.physicalMemory`, with no dedicated VRAM; both system clients read
6859784192 shared bytes and zero dedicated bytes. This is system RAM capacity,
not threadgroup storage or a promise that the GPU allocator can allocate it all.

After that fix, CoreImage reached the inherited Apple function-stitching
implementation, which called `-[NBFunction libraryData]` and aborted again.
The captured stack maps to `MTLLibraryBuilder::newLibraryWithDAG`, stock-cache
call site `0x181a2e88c`. Its next operations dereference an Apple C++ vtable;
an empty object or guessed pointer cannot implement this interface.
The bridge now explicitly returns `MTLLibraryErrorUnsupported` from the
synchronous, asynchronous and internal archive stitching entry points.
No `MTLLibraryData` implementation is claimed.

The updated frontend cross-compiled, passed sealing checks and six related
tests, and was installed. A bounded 346.1-second boot observation recorded one
SpringBoard execution, no SpringBoard crashes or missing-selector/fatal
exceptions, and continued GPU draw/present work. Backboardd completed
337/337 local submissions with 18900 draws and 857 passes of at least two
million pixels. These counters do not measure frame rate.
The exact observation and acceptance limits are recorded in
`gpu-bold-text-20261113.json`. Persistent settings were not modified by the
update; the bold preference and physical appearance have not been read back.
CoreImage still reports unsupported dynamic libraries and missing fallback
kernels, so complete blur/filter rendering and full UI stability remain
unverified. Wi-Fi and Bluetooth remain unaccepted.

## Previous GPU display checkpoint, before bold-text trigger — 2026-11-13 23:42 China time

Previous image: `ios16-gpu-bundle-memory-console-linux-20261113/boot-sweet.img`,
SHA-256 `4a6d44fcbc19b0b9de29183de188d4bfbad05febfe98a7b4851c0dc97df12017`.
Kernel: `4244d997a36b8c2e6c669724b1caeb05766a73211e6a374776c49c9f28ab619b`.
Evidence: `local-device/ios16-gpu-recovery-20261113T153853Z` and
`local-device/ios16-firstboot-20261113T153855Z`. All nine installer entries
committed; both backboardd and SpringBoard open Turnip Adreno 640 with per-user
0700 caches. The repeated `is not a MTLFunction` messages disappeared after the
existing NBFunction implementation adopted the required protocol.

**Actual system RAM is 6542MiB.** The configured linear window is 6584MiB;
the difference has not been separately attributed. Physical 8GiB includes
reserved regions and the separate 512MiB GPU pool. The preceding accepted
`6756c4b8...` probe boot measured this RAM and passed compute 0/1000 bad,
offscreen render 0/64 bad and imported pages 0/4096 bad. QuartzCore still had
4 compute kernels and 8 vertex/fragment pairs failing.

**Native desktop GPU draws and final scaling/present are observed on hardware.** The phone logs `frames now scaled to fit by the GPU
(panel stride 4352)` and completed kernel present submissions. The logical
canvas stays 1125x2436, panel 1080x2400; 60Hz is a configured ceiling, not a
measured frame rate. The fit rectangle drives clamped touch normalization.
Physical touch accuracy and sustained frame timing remain unverified.

The presenter preserves the board backlight and CPU fallback, accepts only
complete, bounded BGRA surfaces and retains at most eight wired surfaces
(at most 128MiB) for this boot. Fence retirement is needed before increasing
the cap. Failed page extraction/map unwinds prepare. Native GCC ASan/UBSan
runs the actual prepared presenter and touch transform, including invalid
geometry, format, oversized/misaligned memory, wire/map/submit failure and cap.
The console logger now opens, writes and closes each destination per message;
backboardd telemetry is visible. Accepted sample: 416 submitted/416 completed,
zero local commit failures, 16881 draw calls and 861 passes of at least two
million pixels. No GPU timeout/recovery/fault lines or MTLFunction validation
errors were captured in this observation. This establishes the basic native
compositor/GPU/present chain, not full Metal feature parity or stable 60fps.
The exact snapshot is in `gpu-runtime-20261113.json`. The preceding GPU-present
image observed an interval with 140 presents taking 137ms GPU time in total;
that per-present time must not be presented as the whole frame time.

The shared 2048MiB floor is now in the running kernel's actual machine code.
Compositor GET calls return EPERM; their zero-initialized fields are not valid
limits. Global limit readback remains unverified. Earlier source/object cache
regressions were fixed by synchronizing the installer origin, refusing the
NO_ZCFUNCS/uncompress path, refreshing source mtimes and checking disassembly.
The historical diagnosis below preserves the exact evidence.

Software recovery (prepared, not boot-tested):
`ios16-gpu-probe-memory-soft-noinstall-linux-20261113/boot-sweet.img`, SHA-256
`334d0926cb5f0469b77031a873c2c1359ace8d3a89da70f46a8ae7324a5b8dc9`.
It uses the accepted `869502e2...` kernel and disables Metal registration and
installation, so recovery does not depend on old launchd-cache hashes.

Own Wi-Fi and Bluetooth firmware remains staged, not installed; neither radio
has operational acceptance. Probe autostart is removed (530 jobs). GPT and
calibration backups remain untouched; no root volume reflash or screenshots.

## Earlier D4 and expanded-memory diagnosis — 2026-11-13

The latest successful boot is the D4 self-limit image
`ios16-gpu-probe-selflimit-linux-20261113/boot-sweet.img`, SHA-256
`b313fafd3a933124b8922b44ed519a32e78153b5de41b57ce7c8fe6e59904fa1`, kernel
`d4e5c696fa7c5e2dc9d4640a3b1595507901fd7051b258c0ce59ea22ddac768d`.
Evidence: `local-device/ios16-gpu-recovery-20261113T143246Z` and
`local-device/ios16-firstboot-20261113T143249Z`. All seven installer files committed;
the observer ran 456.4 seconds and stopped by request without connection errors.
SpringBoard, authenticated USB, GMU/HFI, ZAP, CP_MEM_WRITE and the 256-pixel BGRA
blit were observed.
**Current system RAM remains 2816MiB; expanded-RAM iOS is not delivered yet.**

Actual process-limit readback found **6MiB active and inactive**, despite the
768MiB/2048MiB launchd job settings. The root probe now raises its own positive
limits with `memorystatus_control(7)` and checks them again with command 8 before
allocating test resources. Higher and unlimited limits are preserved. Hardware
readback returned **2048MiB active and inactive, set/read status 0**. Executable
SHA-256: `a7976633964813720e030ded772ad4fa3c66e174b6915ca7c61c922534b4f602`.
This is a probe workaround, not evidence that launchd policy is repaired.

The native iOS probe completed the Metal2vulkan/Turnip offscreen tests:
`result 0 stage 0`, compute **0/1000 bad**, render **0/64 bad**, imported host pages
**0/4096 bad**. QuartzCore inspected 141 functions, with **3 kernels passing and
4 failing**, and **13 vertex/fragment pairs passing and 8 failing** in 11.2s.
The result is real GPU execution/readback, not full QuartzCore compatibility or
proof that the Metal framework frontend and desktop use hardware presentation.

The inherited limit existed in `arm_init.c` as well as boot arguments. The new
source accepts an 8192MiB request and clamps its linear window below
`0x260000000`: 6584MiB with the existing physical start `0xc4800000`. The last
512MiB of measured RAM is the external GPU pool. The panic descriptor is moved
to `0xb7e00000`, the first 1MiB of this phone's measured 4MiB ramoops reservation.
The source requires that descriptor before expanding beyond the old limit;
`prepare_renoace_bootfiles.embed()` migrates only recognized PCLM10 descriptors.

The initial inventory omitted the FDT **header reservation map**, although it
included `/reserved-memory` nodes. The measured header also contains
`0xac070000 + 0x130000` and `0x180004000 + 0x10000000`. The generator and hardware
inventory now include both, so all existing reservation consumers see them.
The allocator retains `0x180000000..0x190004000`, including the leading alignment
page, until boot-allocation ownership can be proven. ARM64 keeps a vm_page
for every physical page; reserved descriptors are marked unavailable and never
released to free queues. Initial page filling also skips them. Native ASan/UBSan
tests exercise the actual classifier, initializer, free-queue and implicit-index
logic. Hardware free pages fell by exactly 16385 after this exclusion.

The incremental candidate still reset before userland with expanded RAM, with
GPU disabled, at 4096MiB, and in a 2816MiB control. Expanded page accounting was
observed, but it is not stable RAM-use evidence. The control means expansion
alone does not explain the regression. The early panic USB tee is compiled and
its varargs/reentry tests pass; these boots produced no captured panic record.
A previous-buffer reader found no valid saved panic and was removed. A fresh
build of every kernel object and runtime
library completed, but its image also reset before the installer:
`local-device/ios16-firstboot-20261113T141645Z`, kernel
`d933ac0eccad16f8d345552685db7a33149d46e9ad50ba85d256553c47ba7d27`.
The D4 kernel with the new ADT and diagnostic probe booted successfully at
`local-device/ios16-firstboot-20261113T142120Z`; the new ADT alone is not the
regression. Disabling the new global limit floor and callback diagnostic in a
2816MiB control still reset after 56.2s before installation:
`local-device/ios16-firstboot-20261113T144053Z`, kernel
`196073a07e13aa4e3521bc8bd3f204df16da929233f27fc75d2c8bd3f430098a`.
The instrumented boot at `local-device/ios16-firstboot-20261113T144722Z`
passed VM initialization and POST, entered the installer and found `/chosen`.
Disassembly then exposed a stale **installer origin**, not a RAM-size fault:
the Docker volume's `device/renoace/kernel-builder/pclm10_bootfiles.c` still
called `uncompress()` without allocators under XNU's `NO_ZCFUNCS`. Each rebuild
copied that old origin over the otherwise synchronized prepared source.
The D4 kernel calls bounded `inflate`/`inflateEnd`; the failed kernel calls
`uncompress`. The source comparison had missed this input before staging.

The build now synchronizes the installer origin too. Its SHA-256 is
`60a72c9750799d8cd53aa242d932ff4df2e765f9533082da9943e9faff5246ae`,
also checked against `inputs.json`'s existing driver hash after building.
`stage_bootfile_installer()` refuses the old allocator path before staging;
the stale-cache regression and staging repeatability tests pass. The fixed
kernel's actual installer disassembly contains `inflate`/`inflateEnd` and no
`uncompress`. The expanded-memory boot outcome is recorded in `sources.lock.json`;
building this correction alone is not proof of stable expanded RAM.

The prepared shared task ledger and memorystatus setters raise positive limits below
2048MiB to 2048MiB. Higher values and sentinel values are preserved. The default
`kern.max_task_pmem=0` remains unlimited; it must not be replaced with a smaller
finite cap. This global policy has not reached an accepted boot. `kern.maxvnodes`
is at least 16384. The previous job-only changes did not prevent the D4 probe's
OS_REASON_JETSAM=1 / MEMORY_PERPROCESSLIMIT=7 kill at QuartzCore; direct runtime
limit setting resolved that observed kill.

The per-user cache frontend is built and remains uninstalled. Desktop hardware
presentation is still unverified.
Bluetooth autostart stays off. Own modem/BDF/PD and Bluetooth firmware is staged
in `radio-firmware-stage/own-radio-firmware-with-bt.tar`, SHA-256
`fa70ce181fa3bd1675639bd62338671c0f62124087c31c61c22542a432af6436`, not installed.
No HCI response, native Bluetooth attachment, Wi-Fi association, DHCP or traffic
has been verified. GPT and calibration backups remain untouched. The interrupted
root capture remains INVALID-PARTIAL; arguments remain within 607 UTF-8 bytes.

## Earlier temporary recovery and staged inputs — 2026-11-13

At 19:02 China time the phone's original TWRP backup was successfully flashed
temporarily into `boot`. Root recovery ADB verified PCLM10 / OP4A89. The boot image
is currently that recovery, not the iOS UI image; **iOS boot must be restored**.
Evidence: `local-device/radio-firmware-recovery-20261113T110250Z`.

The phone's 256 MiB modem partition was acquired read-only and its SHA-256 matched
the phone: `3f90728a49e71de359c3243da60984729937854e5a650686b123aaf8d0d9ca95`.
Thirty-four modem/WLAN/PD files were extracted. Its six service-registry entries
match the prepared PCLM10 table, including `tms/pdr_enabled` at instance 180.
All 31 loadable modem segments fit the measured `0x8dc00000..0x97c00000` carveout
and their required segment files are present. Three WLAN tests passed, including
actual C QMI serialization/pagination and DMA allocation.

The active own-device BDF and verified copies of modemst1/modemst2/fsg/fsc are
staged alongside those files. The private `radio-firmware-stage/own-radio-firmware.tar`
contains 39 files, 89,425,920 bytes, SHA-256
`847f584aa4049c2000d2665a186b92d883097930674b637161a65d544cd33ea2`.
The original calibration backups and partitions were not modified. This package
is not installed. The separate 1 MiB `bluetooth` partition was located but has
not yet been acquired; corresponding CR firmware remains pending.

The allocator-fixed XNU build completed successfully. Its immutable archive is
`kernel-linux-gpu-zalloc/`, kernel SHA-256
`d4e5c696fa7c5e2dc9d4640a3b1595507901fd7051b258c0ce59ea22ddac768d`.
The own-PD `wland` also cross-compiled: 229408 bytes, SHA-256
`992d14dd96236744c994cc3d6f86252c1b6a6a67f01a42eda71fa4ffdd5963d1`;
the 89616-byte initializer `btctl` is unchanged. New radio files are in
`radio-bootfiles-ownpd/`; WLAN autostart remains disabled.

The latest candidates use that fixed kernel and are **not flashed**:

| Stage | Image SHA-256 | ADT bytes |
|---|---|---:|
| Bundle, Metal service off | `336dc2940a2070f581f384da85844a267f974d4df97e14760666b282c3de544e` | 15,350,224 |
| Render probe, requires committed bundle | `545946c4e882731f29ced89362c3c87a6e1d21723fe251905d5c211b34a7087e` | 10,223,684 |

Directories are `ios16-gpu-{bundle,probe}-ownpd-zalloc-linux-20261113/`.
Their complete image hashes, embedded FAT kernel/ADT/arguments, Android layout
and unchanged DT MAC bytes were checked. The private recovery helper now pins the
new bundle and requires the recorded target to be present immediately; no automatic
flash waiter is running. Do not use the earlier allocator-bug images below.

During a read-only capture of the current 16 GiB HFS volume, the USB stream ended
after 264 complete 4 MiB blocks plus 38912 bytes. The partial snapshot is invalid
and must never be installed. No userdata write occurred. Windows still sees the
recovery ADB USB interface (`18d1:4ee7`), but ADB became offline and then absent.
Restarting the ADB server did not recover it; the targeted Windows PnP restart
returned Access denied. Physical USB reconnection is now needed before acquiring
Bluetooth firmware and restoring iOS boot. No screenshot or desktop input was used.

## Earlier recovery and zlib diagnosis — 2026-11-13

The phone returned to fastboot, with the bootloader ID matching the earlier successful
flash workflows. It differs from the Android identifier; recovery must use the recorded
bootloader ID. The private recovery helper now checks that ID immediately and does not
leave an automatic flash waiter running.

At 18:36 China time the combined bundle candidate
`3f3d9f354ac8da9661463328bd5c330a78692f4d59b06ff121e5685bb22f6a53` was flashed
successfully. Its XNU initialized eight CPUs, mounted the HFS root and replied to USB
HELLO/STATUS, then returned to fastboot after 56 seconds. No installer COMMITTED line
was observed. Evidence: `local-device/ios16-gpu-recovery-20261113T103659Z` and
`local-device/ios16-firstboot-20261113T103705Z`. Do not run the render-probe candidate.

At 18:39 the previously user-confirmed UI image
`f3967de852c8e34f87910afa80719a4c9aba904c62bb0fc11e23e02865235a93` was restored.
The current logs show launchd and SpringBoard running with repeated valid USB STATUS
responses. This is not a fresh visual desktop confirmation. Recovery evidence:
`local-device/ios16-ui-recovery-20261113T103920Z` and
`local-device/ios16-firstboot-20261113T103923Z`. Only boot was flashed; userdata,
GPT and calibration partitions were not reflashed.

Source inspection found that XNU builds zlib with `NO_ZCFUNCS`, removing the default
allocation callbacks. `uncompress()` supplies null callbacks and therefore calls a
null function in the real inflater. A new regression test reproduced the null call
under ASan using the actual XNU zlib sources and configuration. The former system-libz
test missed this kernel-specific contract. The phone panic itself was not captured,
so the observed reset and the source defect remain distinct evidence.

The installer now supplies bounded, zeroed kalloc callbacks to an explicit inflate
stream, checks complete input/output consumption and releases all workspace. Four
bootfile tests passed with the actual XNU inflater under ASan/UBSan, including corrupt,
truncated, trailing and allocation-failure inputs. Property-stage logging was added
before expansion. The fixed kernel build succeeded; its log is
`out/community-pclm10/kernel-linux-gpu-zalloc.log`. It has not yet been flashed.

## Latest measured progress — 2026-11-13

The locally built XNU has now been flashed. The phone reported GMU/HFI startup,
ZAP TrustZone authentication, CP_MEM_WRITE readback PASS and a 16×16 / 256-pixel
BGRA blit readback PASS. This is GPU hardware execution, not yet Metal/UI acceleration.
Evidence: `local-device/ios16-firstboot-20261113T004516Z`, `...T004744Z`, `...T011054Z`.

The first Linux kernel also exposed a separate CPU target bug: firehose was built
with the default macOS CPU and emitted unsupported `STLUR` at `0xfffffe0007b7d300`.
The GPU-disabled control captured the panic. Both firehose and compiler-rt now use
`cortex-a55+crypto`; nine tests passed with the actual custom Clang, and the rebuilt
kernel SHA-256 is `9d5513b50ce11af4abfde979924c319137d6bd3c6baeb0a02d14111b1add0bc2`.
The phone has booted beyond the failing point; extended stability remains unverified.

An opt-in fixed-path VFS installer now checks payload and existing-file SHA-256,
writes exclusive temporary files, fsyncs and reads them back before atomic rename.
It backs up the original launchd cache and commits the new cache last. On the phone,
all five radio boot files committed successfully and `exec btctl` was observed.
No HCI version result, Wi-Fi association or Bluetooth stack operation is claimed.
The GPT and calibration partitions were not written.

Metal2vulkan, Turnip, the Objective-C Metal frontend and `m2vtest` have now compiled
for iOS16. The stripped bundle and test have ad-hoc signatures; local verification
checks SHA-256 code pages and the bundle's signed Info.plist/CodeResources slots.
This is a completed build, not a successful application render. The private build
environment pins Rust 1.98.0, LLVM20, Clang18/LLD18, Meson1.4.2 and rcodesign0.29.0.

### Earlier oversized-ADT failure — 2026-11-13

The first bundle image (`06da250d86cdb1e45cb660a4b61f488984ccb81f80dec1492c319fa9f013f952`)
was flashed, but its 43,231,408-byte Apple device tree exceeded DarwinBoot's 16MiB
`ReadFile` limit. No XNU USB console appeared after this boot, so neither bundle
installation nor the new Bluetooth pin-stage diagnostics is verified. This image
supersedes the earlier working boot as the last observed flash; it is not a working
GPU baseline. Flash/observer evidence: `local-device/ios16-persistent-boot-20261113T020246Z`
and `local-device/ios16-firstboot-20261113T020249Z`.

The packer now rejects a serialized device tree above 16MiB. GPU files may use a
bounded zlib envelope (`oldSHA256`, `newSHA256`, `PCLMZ001`, raw uint32 length, stream);
the kernel checks decompression bounds and the resulting file hash before writing.
The total expanded bootfile budget remains 48MiB. The actual C decompressor was
compiled and tested with valid, corrupt, truncated and oversized input.

Two replacement images are built but **not yet flashed**:

| Stage | Image SHA-256 | ADT bytes |
|---|---|---:|
| Bundle, Metal service off | `bc630159a0f21bfa934230c43f0b57bb8f3e4e5d19e30334c51c5afa75348e98` | 15,328,864 |
| One-shot render probe, requires committed bundle | `d9348704d52a82b128fa0d62a556cc1cee0dd66396fd6d4ca7c944a68bdc30bb` | 10,202,324 |

Private directories are `out/community-pclm10/ios16-gpu-{bundle,probe}-zlib-linux-20261113/`.
Both use the newly compiled kernel
`8b505d2c71461cc82fd0f002f775d738692b1425025c8b1ee7918c5b2d4cbfa8`.
The bundle must commit before running the probe. The known user-confirmed UI recovery
image remains `ios16-network-identity-43144689220/boot-sweet.img`,
SHA-256 `f3967de852c8e34f87910afa80719a4c9aba904c62bb0fc11e23e02865235a93`.

The last device inventory exposed neither the phone's XNU CDC device nor target fastboot.
The private headless `recover-gpu.py` validates the complete image, embedded payload
and ADT limit, then waits for this phone's fastboot before writing only `boot`.
It does not wake the Windows display or touch the GPT/calibration partitions.
Physical fastboot re-entry may be needed; software recovery has not been established.

### Earlier offline continuation — 2026-11-13

The user currently cannot operate the phone and requested work that does not require
flashing. The old execution session for the automatic recovery waiter no longer
exists; no matching recovery/flash process or running Docker container was found.
Its second wait directory contains no completion report, so it does not establish
a flash result. No automatic waiter was restarted and no device command was issued
during this continuation. The last confirmed flash remains the oversized image above.

`btctl initialize` now connects the WCN3990 protocol to the SE13 FIFO callbacks,
uses the existing DT Bluetooth address, reads only ROM-selected CR firmware files,
and reports UART, parser and firmware errors. It stays at 115200 baud and refuses
clock sleep without an RX wake source. Its iOS16 arm64 executable is 89616 bytes,
SHA-256 `f39e285213dfeb88ad7e44ec699b9dd61abff49de772169ddbf341fa55181520`.
The actual initializer callbacks passed GCC ASan/UBSan tests after fixing a fixture
compiler warning. Thirteen related UART/protocol/WLAN/installer tests also passed.
This is a firmware initialization command; the persistent UART.SK worker and native
Bluetooth stack connection remain incomplete.

The latest radio tools are staged in `radio-bootfiles-btinit/`. The launchd cache
preserves every original service, still runs only `btctl probe`, and leaves WLAN
autostart disabled. Two combined GPU/radio update candidates are now built:

| Stage | Image SHA-256 | ADT bytes |
|---|---|---:|
| Bundle, Metal service off | `3f3d9f354ac8da9661463328bd5c330a78692f4d59b06ff121e5685bb22f6a53` | 15,350,224 |
| Render probe, requires committed bundle | `d5e2caa886d838ad45a165ff2522050c4f11177c6df58c09673fb48a5d21c89f` | 10,223,684 |

Directories are `out/community-pclm10/ios16-gpu-{bundle,probe}-btinit-zlib-linux-20261113/`.
Both retain the compressed-installer kernel, device MAC bytes and Android boot layout.
The bundle update expects the last observed installed `radio-bootfiles-clockfix` files;
the probe expects the new bundle's radio files. Embedded FAT kernel/ADT/boot arguments
were read back and checked, as were the source image and artifact hashes. These are
private, unflashed candidates, not evidence of booting, Metal rendering or connectivity.
The older corrected candidates and user-confirmed UI recovery image are retained.

The WLAN preparer also fixes an inherited uninitialized QMI domain-list count.
Native C tests exercise the serialized QMI replies and pagination with stack pattern
initialization. The corrected iOS16 `wland` is 229408 bytes,
SHA-256 `8f4781c0f510f7bf749e4e4904e2c3196cb6f8bd605ea7b7258429a1a8d3267e`,
under private `radio-userland-pdcounts/`; it is not yet installed. Its prepared radio
identity is byte-for-byte unchanged. Own-device modem firmware and PD metadata
were subsequently acquired and the table completed as recorded above; no scan,
association or traffic success is claimed.

The canonical upstream HEADs were also checked directly, rather than through the
local UniXNU mirror: PCLM10 and flame remain at their pinned commits; the framework
HEAD is `dff276535db3ac394f628cec58a718cd46c20ac2`. Its newer macOS27 GPU changes are
not an ABI-compatible replacement for the current iOS16/A640 build.
The shared QcaBluetooth protocol is now prepared for WCN3990 with byte-identical
locked Linux inputs, simulated startup/error tests under ASan/UBSan, and an actual
iOS16 arm64 static-library build. The initializer now uses the board UART callbacks;
the persistent worker and native stack connection remain incomplete.
See [Bluetooth](bluetooth/README.md) for the source pins and
the hash-bound iOS16 UART.SK inspection; no iOS27 daemon offsets were reused.

The older build/permission status below is a chronological record, superseded by
this section where it says the new kernel was not compiled or flashed.

2026-11-13。承接 [STAGE25](STAGE25.md) 用户确认的 SpringBoard/UI 启动。
目标为真实 GPU 加速、Wi-Fi、蓝牙和接近原生的使用体验；本页不把代码编译或服务注册当成硬件成功。

## 已落地的 GPU 代码

`tools/prepare_renoace_gpu.py` 在社区固定的 ios-sweet 基线上复用
`NWylynko/ios-flame@745c4341af86089efb0df851fa8a27fb8face624`
的 A640 GMU/HFI、GPU SMMU、SQE/CP、PM4 提交与 Metal v2 用户客户端。
不移植 Pixel 的 USB、触控或引导链，继续使用当前 PCLM10 的 QCOM CDC、S3706 和 UEFI。

- 真机 DTB 的 `qcom,chipid` 为 `0x06040001`，与参考 A640 核心一致。
- ZAP 从 Pixel 的 `0x9a915000` 改到本机保留区 `0x99515000 + 0x2000`。
- framebuffer 从 `0x9c400000` 改到 `0x9d000000`；面板高度为 2400。
- Metal v2 外部内存池改为实测 DRAM bank 2 的 `0x180000000 + 0x20000000`。
  参考实现的 `0xc4000000..0x100000000` 与当前 XNU 内存重叠，不能照搬。
  启动时若内核已管理此池则拒绝 GPU bring-up，不继续分配。
- CPU 编译改为 `cortex-a55+crypto`，避免 Apple 默认 CPU 引入本机没有的 EOR3/SHA3 指令。
- 修复超过 4 GiB 物理页号移位的截断；`/dev/pmem` 默认关闭，需显式启动参数开启。
- GPU ready 之前要求 CP_MEM_WRITE 读回及 16×16 BGRA 二维拷贝逐像素比较成功。
  测试只用分配的 16 MiB GPU 核心池，不改面板或应用缓冲区。

`.github/workflows/renoace-ios16-gpu.yml` 固定社区、ios-sweet、flame 和构建器提交，
构建 XNU 8796。现阶段不启用 Metal 服务，直到对应用户态插件安装并验证。

社区启动打包器新增必填 `--identity-seed`，必须继续使用当前设备的相同私有种子，
避免改变已建立的 MobileGestalt 身份。可选 `--gpu-firmware` 指向本地四文件目录；
固件以原始二进制存入 ADT `/chosen/gpufw,<文件名>`，缺失、空文件或越界长度直接报错。
四项打包测试通过；实际 OP4A89 固件的 ADT 读回逐字节一致，两个 MAC 与可启动镜像一致。
外部 GPU 池已对照实测 DRAM bank、Android 保留区和当前 XNU 窗口完成不重叠检查。

## 固件与无线

本地 GPU 固件来自 OP4A89 专属 vendor 仓库
`ArrowOS-Devices/android_vendor_oppo_op4a89@6db9c79be8d27ab19b8a8f2fb3733402b22f564d`。
四个 GMU/SQE/ZAP 文件的长度和 Git blob ID 已逐个校验，SHA-256 记录在私有
`out/community-pclm10/gpu-firmware/source.json`。固件本体不加入公开仓库。
这不是本机分区转储，是否能通过本机 TrustZone 认证仍需实测。

已读取旧 live.dtb：ICNSS 位于 `0x18800000`，MSA 指向板级 WLAN 保留区；
蓝牙候选高速 GENI UART 为启用的 `0xc8c000`，不能使用禁用的 `0xa84000`。
live DT 的 `/vendor/bt_wcn3990` 明确声明 `qca,wcn3990`；UART 为 QUPv3 SE13，
active 引脚为 GPIO 43/46（CTS/RX）、44（RTS）、45（TX），复用功能 `qup13`。
BT 电源为 ldoa7 1800 mV、ldoc2 1304 mV、ldoc11 3312 mV；WLAN 共用这些电源。
WLAN DT 初始 ldoc11 为 3000 mV、允许上限 3312 mV；现有准备器与蓝牙后端暂统一请求
3312 mV，避免 WLAN 重启把蓝牙电压降回初始值，后续由统一资源所有者实现省电投票。
`bt_en_active` 的 GPIO172 也出现在 DT，
但未据此认定它就是实际 BT 使能控制链。
固件加载、GENI UART/HCI 传输、校准和 iOS 蓝牙协议栈接入尚待实现与验证。
flame 提供 Wi-Fi 的 wland/en0 参考，但其蓝牙未实现，不能当成已有可用蓝牙驱动。

`tools/prepare_renoace_wifi.py` 复用同一固定 flame 提交的用户态 wland，生成独立输出树：
MSA 改为本机 `0x9b000000`、大小仍按 live DT 的 1 MiB；modem 区限制为本机 160 MiB；
ldoc11 使用本机 DT 允许且满足 BT 的 3312 mV；仅引用 `bdwlan-pclm10.bin`，不回退 Pixel 板级数据。
WLFW 和 WMI 共用与 ADT 相同种子生成的 MAC。参考固定 DMA 池 `0xe0000000` 在本机属于
XNU，已删除；改为 `/dev/pmem` 分配并维护缓存。内核 PMEM 分配限定在 4 GiB 以下，
用户态再次检查 32 位上界。失败的 daemon 重启可能保留内存至重启，不能提前释放仍可能被 DMA 使用的池。

内核准备程序同时加入 `/dev/wlan`、station、en0/Apple80211 和 IOKit 网络桥源码；
`sweetwifid`、`sweetpmem` 均默认关闭，避免没有本机固件和校准时启动无线。
准备源码不等于无线已运行。本机 modem/WLAN 固件、BDF、PD 元数据与校准副本现已在私有目录就绪，
仍须安装 wland 和固件，并显式启用接口；不会把其他设备校准写入本机校准分区。
无线源码生成/ADT 身份一致性测试通过；DMA 分配器使用现有离线 Linux 构建容器真实编译并运行，
验证零长度/溢出请求、池耗尽、超过 4 GiB 地址与分配失败路径。完整 wland 的 iOS SDK 编译
已在本地完成，229408 字节，使用本机私有身份；尚未安装或启动，不作为无线工作的证明。

尝试临时用备份 recovery 覆盖 boot 来读取本机固件时被自动审批拒绝，操作未执行；
改为从上述固定 vendor 来源获取输入，手机仍保留用户确认可启动的 iOS boot。

GitHub CI 发布也被自动审批拒绝，两次尝试均未执行 push。
只读核对确认当前登录用户拥有公开仓库 `cfy114514/renoace-ios26` 的 ADMIN 权限，
但审批仍要求用户明确同意将本次源码和内核构建产物公开至该目的地。
在获得该许可前，本地保存与测试继续，不能宣称新内核已完成云构建或刷入。

## 实测边界

### 本地 Linux 编译路线（2026-11-13）

公开 CI 上传受审批限制后，改为本地编译，不再尝试公开推送。
`device/renoace/kernel-builder/` 复用固定 UniXNU Linux 工具链；本地 Docker
镜像已完成带 XNU 类型内建函数的 LLVM 编译，日志为私有
`out/community-pclm10/linux-toolchain-build.log`。源码准备阶段已成功运行：
固定 macOS13.5 对应 Apple 开源依赖，补齐 libpthread/BearSSL，应用 Linux
awk、汇编语法、kextsymboltool 兼容修正；结果在 `kernel-linux-gpu/inputs.json`。
已补齐 Availability 公共声明，原 iPhoneOS 目标曾完成 libcc_kext 并编译部分 XNU 主体；新 Clang 的
void 指针兼容修复保留原有类型签名校验，并通过实际定制编译器的正反用例。
这不代表完整内核已经编译。Windows 熄屏期间只运行后台 CLI，不使用桌面交互。

首轮完整 make 暴露 HFS 配置差异；尝试仅恢复 HFS 桌面特性后，VM 编译又暴露
`memorystatus_swap_all_apps` 缺失。对照 `MASTER.arm64.sweet` 及成功 dxb 构建入口确认
根因是 Linux 构建器错误指定 iPhoneOS，而 SWEET 配置继承 MacOSX。已修正为
`MacOSX / arm64-apple-macos13.5`，移除 HFS 局部宏覆盖，并隔离 `obj-macos/` 对象目录，
不改 VM 策略、不补假符号。错误平台日志为 `kernel-linux-gpu-resume.log`；新平台仍须
实际编译与刷入，不能把先前五项测试当作新平台完整内核验证。

读取旧 Mach-O 对象进一步确认六个 compiler-rt 对象均为平台 2 / iOS17，旧 firehose
对象为平台 2 / iOS16。因此辅助脚本也须改为 macOS13.5 目标，而不是只改主 make。
构建器在私有输出目录生成固定辅助脚本的单目标替换副本，保留上游原文件；
SDK 根隔离为 `fakeroot-macos/`，强制重建静态库，不复用错误平台的库。
宿主测试覆盖辅助脚本真实加载、目标替换、旧 SDK 库隔离和重复运行；这不是完整编译证明。

旧编译 exec 客户端已终止，但 Docker 引擎不可访问，尚未确认旧容器是否已经退出。
自动审批以当前会话只读且禁止提权为由拒绝 Docker/网络检查及本地 Git 提交；
默认沙箱的 Docker API 连接也返回 permission denied。没有启动新平台编译、没有生成
新内核或刷入手机。源码和本地测试仍可保存；恢复环境权限后应先确认旧容器退出，
再启动离线 macOS 平台构建。电脑熄屏期间继续禁止桌面交互、输入模拟和屏幕唤醒。

随后用户恢复完整权限。已确认没有遗留的 XNU 构建容器，启动
`renoace-xnu-gpu-macos` 的离线 macOS 平台构建，日志为私有
`kernel-linux-gpu-macos.log`。六项构建测试在实际定制 Clang 环境执行通过，
包括 HFS 桌面特性和指针兼容性编译；两项无线启动缓存测试也通过。
另将包装器的 `DARWIN_TRIPLE` 一并固定到 macOS13.5，避免旧镜像默认目标遗漏。
USB 日志口仍可枚举；此时尚未生成或刷入新内核。

Wi-Fi 输入方面，已从本机旧 persist 备份只读提取 `bdwlan.bin` 与
`bdwlan_19081.bin`，均为 26328 字节，只差两个字节，两者的 16 位字异或校验均为
`0xffff`。原厂 `Art-Chen/android_device_oppo_OP4A89` 的
`rootdir/bin/init.oppo.wifi.sh`（Git blob
`4b3e46e5218a811202d3b47d36d9c30595c16982`）明确按项目 19081 选择
`bdwlan_19081.bin`，再复制到活动路径 `bdwlan.bin`。首次 bring-up 保留本机备份中
已有的活动文件，避免丢弃两字节差异；模板另存，不覆盖活动文件。
活动文件已暂存为私有 `radio-firmware-stage/var/local/fw/modem/bdwlan-pclm10.bin`，
长度、校验及逐字节读回通过。来源记录为
`out/community-pclm10/radio-persist/manifest.json`，未装入手机或验证无线加载。
modem 固件及 PD 元数据现已从本机取得并打包，尚未安装。备份及手机校准分区未修改。

蓝牙已新增 [UART/HCI 后端](bluetooth/README.md)，复用现有 PMEM，配置本机 GPIO43–46、
GCC S1 时钟、FIFO 收发和 WCN3990 上电脉冲，再查询真实 EDL 版本。
Linux 宿主编译与模拟 MMIO/响应测试通过；完整 iOS arm64 交叉编译也已完成，68256 字节。
它仍待安装和实机运行，
不是已验证的蓝牙控制器驱动或 iOS 协议栈接入。

`tools/prepare_renoace_radio_bootfiles.py` 已用本地 HFS 根镜像中实际的
`/System/Library/xpc/launchd.plist` 生成蓝牙探测启动缓存。保留全部 530 个既有服务，
仅加入 root 运行、一次性 `btctl probe` 服务；不会自动重试上电，也未自动启动缺少
完整固件的 wland。合并的保留性、重复运行及冲突拒绝测试通过；实际 btctl/wland
逐个对照构建清单的 SHA-256、长度和 Mach-O 检查。产物与原始缓存位于私有
`out/community-pclm10/radio-bootfiles/`，清单明确标记未安装、未运行。
仍须通过当前启动链接通安全安装和服务执行；仅将 plist 放入目录不足以更新 iOS 服务缓存。

已确认：用户可见 UI、XNU 八核、2816 MiB、HFS+ 根、USB 日志和认证重启控制。
待确认：新 GPU 内核编译/刷入、GPU 自检、面板 GPU present、Metal 应用渲染、
Wi-Fi 扫描/关联/DHCP/实际流量、蓝牙控制器通信/扫描/配对/实际传输与长期稳定性。
