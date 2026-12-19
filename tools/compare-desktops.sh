#!/bin/sh
# Vortex OS: compare the memory of desktop sessions (dev tool, not in the image).
#
# Starts each candidate on a virtual X server (Xvfb) with its own D-Bus
# session, waits, then sums the proportional set size (PSS) of the session's
# processes. Xvfb, the D-Bus daemon and this script's helpers are excluded,
# so only the desktop itself is counted.
#
# The results are real measurements, but Xvfb has no GPU, input devices,
# network or sound. They compare desktops with each other; they do not
# predict the idle RAM of a booted PC.
#
# Run as a normal user:  sh tools/compare-desktops.sh [runs] [seconds]
# Needs: xvfb, xauth, dbus-daemon and the candidate desktops installed.
set -eu
if [ "${1:-}" = "--sum" ]; then
    total=0
    for dir in /proc/[0-9]*; do
        [ -O "$dir" ] || continue
        comm=$(cat "$dir/comm" 2>/dev/null) || continue
        case "$comm" in
            Xvfb|xvfb-run|xauth|dbus-daemon|dbus-run-sessio|sh|sleep|cat|awk) continue ;;
        esac
        kb=$(awk '/^Pss:/ {print $2}' "$dir/smaps_rollup" 2>/dev/null) || kb=0
        total=$((total + ${kb:-0}))
        printf '    %-16s %6s kB\n' "$comm" "${kb:-0}" >&2
    done
    echo "$total"
    exit
fi
self=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)/$(basename -- "$0")
runs=${1:-3}
wait=${2:-20}
for candidate in \
        "IceWM|icewm-session --nobg --notray" \
        "Openbox + tint2|openbox --sm-disable & tint2" \
        "Fluxbox|fluxbox" \
        "Xfce minimal|xfce4-session"; do
    name=${candidate%%|*}
    session=${candidate#*|}
    i=1
    while [ "$i" -le "$runs" ]; do
        echo "$name, run $i:"
        kb=$(xvfb-run -a -s "-screen 0 1280x720x24" dbus-run-session -- \
            sh -c "$session >/dev/null 2>&1 & sleep $wait; sh '$self' --sum")
        echo "  total $kb kB ($((kb / 1024)) MiB)"
        i=$((i + 1))
    done
done
