#!/system/bin/sh
# Apply the tested fallback to this Recovery boot before connecting the wall adapter.
set -eu
[ "$(getprop ro.bootmode)" = recovery ] &&
    [ "$(getprop ro.product.device)" = OP4A89 ] &&
    [ "$(getprop ro.product.model)" = PCLM10 ] || exit 1
setting=/sys/module/oplus_battery_msm8150Q/parameters/pd_disabled
case "$(cat "$setting")" in
    0) echo 1 > "$setting" ;;
    1) ;;
    *) exit 1 ;;
esac
[ "$(cat "$setting")" = 1 ] && echo "Recovery PD disabled for this boot"
