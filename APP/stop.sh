#!/usr/bin/env bash
set -euo pipefail

# Stop Script for Multimeter Web App (Linux)
# Stops frontend, backend, and Raspberry Pi camera SSH session started by start.sh.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="$SCRIPT_DIR/.run"

RASPBERRY_IP="${RASPBERRY_IP:-dietpi.local}"
RASPBERRY_SSH_USER="${RASPBERRY_SSH_USER:-root}"
RASPBERRY_SCRIPT="${RASPBERRY_SCRIPT:-CAM_live_raspberry.py}"
CONFIGURE_LINUX_ETHERNET="${CONFIGURE_LINUX_ETHERNET:-1}"
LINUX_ETHERNET_IFACE="${LINUX_ETHERNET_IFACE:-}"

run_privileged() {
    if [ "$(id -u)" -eq 0 ]; then
        "$@"
    else
        sudo "$@"
    fi
}

detect_linux_ethernet() {
    local iface type

    if [ -n "$LINUX_ETHERNET_IFACE" ]; then
        printf '%s\n' "$LINUX_ETHERNET_IFACE"
        return 0
    fi

    if [ -f "$RUN_DIR/linux_ethernet_iface.txt" ]; then
        head -n 1 "$RUN_DIR/linux_ethernet_iface.txt"
        return 0
    fi

    for path in /sys/class/net/*; do
        iface="${path##*/}"

        case "$iface" in
            lo|docker*|br-*|veth*|virbr*|wlan*|wl*)
                continue
                ;;
        esac

        if [ -d "$path/wireless" ]; then
            continue
        fi

        type="$(cat "$path/type" 2>/dev/null || true)"
        if [ "$type" = "1" ]; then
            printf '%s\n' "$iface"
            return 0
        fi
    done

    return 1
}

reset_linux_ethernet() {
    local iface connection

    iface="$(detect_linux_ethernet)" || {
        echo "WARNING: No Ethernet interface found. Set LINUX_ETHERNET_IFACE or reset DHCP manually."
        return 0
    }

    echo "Resetting Linux Ethernet interface $iface to DHCP/auto..."

    if command -v nmcli >/dev/null 2>&1; then
        if [ -f "$RUN_DIR/linux_ethernet_connection.txt" ]; then
            connection="$(head -n 1 "$RUN_DIR/linux_ethernet_connection.txt")"
        else
            connection="$(nmcli -t -f NAME,DEVICE connection show | awk -F: -v dev="$iface" '$2 == dev { print $1; exit }')"
        fi

        if [ -n "${connection:-}" ]; then
            run_privileged nmcli connection modify "$connection" \
                ipv4.method auto \
                ipv4.addresses "" \
                ipv4.gateway "" \
                ipv4.dns "" \
                ipv4.never-default no
            run_privileged nmcli connection up "$connection" >/dev/null || run_privileged nmcli device reapply "$iface" >/dev/null || true
            rm -f "$RUN_DIR/linux_ethernet_connection.txt" "$RUN_DIR/linux_ethernet_iface.txt"
            return 0
        fi
    fi

    if command -v ip >/dev/null 2>&1; then
        run_privileged ip addr flush dev "$iface" || true
    fi

    if command -v dhclient >/dev/null 2>&1; then
        run_privileged dhclient -r "$iface" >/dev/null 2>&1 || true
        run_privileged dhclient "$iface" >/dev/null 2>&1 || true
    elif command -v networkctl >/dev/null 2>&1; then
        run_privileged networkctl renew "$iface" >/dev/null 2>&1 || true
    fi

    rm -f "$RUN_DIR/linux_ethernet_iface.txt"
}

echo
echo " Multimeter Web App - Stop"
echo

stop_pid_file() {
    local name="$1"
    local pid_file="$RUN_DIR/$name.pid"

    if [ ! -f "$pid_file" ]; then
        return 0
    fi

    local pid
    pid="$(cat "$pid_file")"

    if [ -n "$pid" ] && kill -0 "$pid" >/dev/null 2>&1; then
        echo "Stopping $name (PID $pid)..."
        kill "$pid" >/dev/null 2>&1 || true
        sleep 1
        kill -9 "$pid" >/dev/null 2>&1 || true
    fi

    rm -f "$pid_file"
}

stop_port() {
    local port="$1"
    local pids=""

    if command -v lsof >/dev/null 2>&1; then
        pids="$(lsof -ti "tcp:$port" 2>/dev/null || true)"
    elif command -v fuser >/dev/null 2>&1; then
        pids="$(fuser "$port/tcp" 2>/dev/null || true)"
    fi

    if [ -n "$pids" ]; then
        echo "Stopping process(es) on port $port..."
        kill $pids >/dev/null 2>&1 || true
        sleep 1
        kill -9 $pids >/dev/null 2>&1 || true
    fi
}

stop_pid_file "frontend"
stop_pid_file "backend"
stop_pid_file "raspberry"

stop_port 3000
stop_port 5000

echo "Stopping local SSH session to Raspberry..."
pkill -f "ssh $RASPBERRY_SSH_USER@$RASPBERRY_IP" >/dev/null 2>&1 || true

echo "Requesting Raspberry camera process stop..."
ssh "$RASPBERRY_SSH_USER@$RASPBERRY_IP" "pkill -f '$RASPBERRY_SCRIPT'" >/dev/null 2>&1 || true

if [ "$CONFIGURE_LINUX_ETHERNET" = "1" ]; then
    reset_linux_ethernet || echo "WARNING: DHCP reset failed. Run with sudo or reset the Ethernet interface manually."
fi

echo
echo "Done."
