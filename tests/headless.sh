#!/bin/sh
# Runs a command in a private, invisible GNOME display, with a temporary home.
# Keeps tests from stealing focus, opening windows or touching the user's data.
set -eu
for program in mutter dbus-run-session; do
    command -v "$program" >/dev/null || { echo "headless: $program ausente" >&2; exit 77; }
done
if [ -z "${EMAUS_HEADLESS:-}" ]; then
    work=$(mktemp -d)
    trap 'rm -rf --one-file-system "$work"' EXIT
    mkdir -m 700 "$work/run" "$work/home"
    # Without service directories the bus cannot start portals, whose FUSE
    # mounts would end up inside the directory removed above.
    cat >"$work/bus.conf" <<BUS
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>session</type>
  <listen>unix:dir=$work/run</listen>
  <policy context="default">
    <allow send_destination="*" eavesdrop="true"/>
    <allow eavesdrop="true"/>
    <allow own="*"/>
  </policy>
</busconfig>
BUS
    status=0
    env -u DISPLAY -u WAYLAND_DISPLAY -u XDG_DATA_HOME -u XDG_CONFIG_HOME \
        -u DBUS_SESSION_BUS_ADDRESS \
        EMAUS_HEADLESS="$work" HOME="$work/home" XDG_RUNTIME_DIR="$work/run" \
        GSETTINGS_BACKEND=memory GDK_BACKEND=wayland \
        GTK_A11Y=none GIO_USE_VFS=local GDK_DEBUG=no-portals ADW_DISABLE_PORTAL=1 \
        dbus-run-session --config-file="$work/bus.conf" -- "$0" "$@" || status=$?
    exit "$status"
fi
mutter --headless --wayland --no-x11 --wayland-display emaus-test \
    --virtual-monitor 1280x900 >"$EMAUS_HEADLESS/mutter.log" 2>&1 &
compositor=$!
trap 'kill "$compositor" 2>/dev/null || true' EXIT
tries=0
while [ ! -S "$XDG_RUNTIME_DIR/emaus-test" ]; do
    tries=$((tries + 1))
    if [ "$tries" -gt 100 ] || ! kill -0 "$compositor" 2>/dev/null; then
        cat "$EMAUS_HEADLESS/mutter.log" >&2
        exit 1
    fi
    sleep 0.1
done
export WAYLAND_DISPLAY=emaus-test
"$@"
