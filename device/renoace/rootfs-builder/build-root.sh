#!/bin/bash
set -euo pipefail
cd /workspace

INPUT=out/community-pclm10/ios16-inputs/extracted
IMAGE=/dev/vda
[[ $EUID -eq 0 ]]
modprobe hfsplus
modprobe virtio_blk
udevadm settle
[[ -b $IMAGE && $(blockdev --getsize64 "$IMAGE") == 17179869184 ]]
[[ $(blkid -s TYPE -o value "$IMAGE") == hfsplus && $(blkid -s LABEL -o value "$IMAGE") == iOSRoot ]]
hostname localhost
sudo() { "$@"; }
export -f sudo
# The Windows reference checkout may contain CRLF shell scripts.
if [[ ${1:-} != --finish-existing ]]; then
    bash <(sed 's/\r$//' references/ios-sweet/tools/mkiosroot.sh) \
        "$INPUT/OS.dmg" "$INPUT/SystemOS.dmg" "$INPUT/AppOS.dmg" "$IMAGE" 16G
fi

ROOT=$(mktemp -d)
cleanup() {
    if mountpoint -q "$ROOT"; then umount "$ROOT" || true; fi
    rmdir "$ROOT" 2>/dev/null || true
}
trap cleanup EXIT
mount -t hfsplus -o force "$IMAGE" "$ROOT"
python3 references/community-pclm10/scripts/sweet/sweet-root-tweaks.py "$ROOT"
python3 - "$ROOT" <<'PY'
import hashlib, os, pathlib, plistlib, stat, sys
root = pathlib.Path(sys.argv[1])
launchd = root / 'sbin/launchd'
assert hashlib.sha256(launchd.read_bytes()).hexdigest() == '12370e5ee35bf28ae479b6c4b4455f4f4693ab803e37c5eb3032537c18cac61c'
version = plistlib.loads((root / 'System/Library/CoreServices/SystemVersion.plist').read_bytes())
assert (version['ProductVersion'], version['ProductBuildVersion']) == ('16.7.16', '20H392')
assert (root / 'System/Library/CoreServices/SpringBoard.app/SpringBoard').is_file()
cache = root / 'private/preboot/Cryptexes/OS/System/Library/Caches/com.apple.dyld'
files = list(cache.glob('dyld_shared_cache_arm64*'))
assert len(files) >= 43
for path in files:
    linked = root / 'System/Library/Caches/com.apple.dyld' / path.name
    assert os.stat(linked).st_ino == os.stat(path).st_ino
diagnostics = root / 'private/var/db/diagnostics'
assert diagnostics.stat().st_uid == 272 and stat.S_IMODE(diagnostics.stat().st_mode) == 0o751
pref = root / 'private/var/mobile/Library/Preferences/com.apple.purplebuddy.plist'
assert pref.stat().st_uid == 501 and stat.S_IMODE(pref.stat().st_mode) == 0o600
assert plistlib.loads(pref.read_bytes())['SetupFinishedAllSteps']
print('ROOTFS_CONTENTS_OK: real launchd, SpringBoard, dyld links, owners and setup preferences')
PY
sync
umount "$ROOT"
fsck.hfsplus -f -n "$IMAGE"
printf '%s\n' ROOTFS_VALIDATION_OK
