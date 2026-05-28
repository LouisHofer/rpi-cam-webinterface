#!/usr/bin/env bash
set -euo pipefail

# Quick Start Script for Multimeter Web App (Linux)
# Starts Raspberry Pi camera stream, local backend, and frontend.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_DIR="$SCRIPT_DIR/.run"
mkdir -p "$RUN_DIR"

RASPBERRY_HOST="${RASPBERRY_HOST:-dietpi.local}"
RASPBERRY_IP="${RASPBERRY_IP:-$RASPBERRY_HOST}"
RASPBERRY_SSH_USER="${RASPBERRY_SSH_USER:-root}"
RASPBERRY_SCRIPT_DIR="${RASPBERRY_SCRIPT_DIR:-Documents/CAM_readIN}"
RASPBERRY_SCRIPT="${RASPBERRY_SCRIPT:-CAM_live_raspberry.py}"
START_RASPBERRY="${START_RASPBERRY:-1}"
CONFIGURE_LINUX_ETHERNET="${CONFIGURE_LINUX_ETHERNET:-1}"
LINUX_ETHERNET_IFACE="${LINUX_ETHERNET_IFACE:-}"
LINUX_ETHERNET_IP="${LINUX_ETHERNET_IP:-192.168.20.85}"
LINUX_ETHERNET_PREFIX="${LINUX_ETHERNET_PREFIX:-24}"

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

configure_linux_ethernet() {
    local iface connection

    iface="$(detect_linux_ethernet)" || {
        echo "WARNING: No Ethernet interface found. Set LINUX_ETHERNET_IFACE or CONFIGURE_LINUX_ETHERNET=0."
        return 0
    }

    echo "$iface" >"$RUN_DIR/linux_ethernet_iface.txt"
    echo "Configuring Linux Ethernet interface $iface: static $LINUX_ETHERNET_IP/$LINUX_ETHERNET_PREFIX..."

    if command -v nmcli >/dev/null 2>&1; then
        connection="$(nmcli -t -f NAME,DEVICE connection show --active | awk -F: -v dev="$iface" '$2 == dev { print $1; exit }')"

        if [ -n "$connection" ]; then
            echo "$connection" >"$RUN_DIR/linux_ethernet_connection.txt"
            run_privileged nmcli connection modify "$connection" \
                ipv4.method manual \
                ipv4.addresses "$LINUX_ETHERNET_IP/$LINUX_ETHERNET_PREFIX" \
                ipv4.gateway "" \
                ipv4.dns "" \
                ipv4.never-default yes
            run_privileged nmcli connection up "$connection" >/dev/null
            return 0
        fi
    fi

    if ! command -v ip >/dev/null 2>&1; then
        echo "WARNING: Cannot configure Ethernet because neither nmcli nor ip is available."
        return 0
    fi

    run_privileged ip link set "$iface" up
    run_privileged ip addr flush dev "$iface"
    run_privileged ip addr add "$LINUX_ETHERNET_IP/$LINUX_ETHERNET_PREFIX" dev "$iface"
}

resolve_ipv4() {
    local host="$1"
    local ips link_local first_ip

    if command -v getent >/dev/null 2>&1; then
        ips="$(getent ahostsv4 "$host" 2>/dev/null | awk '{print $1}' | sort -u || true)"
    else
        ips=""
    fi

    link_local="$(printf '%s\n' "$ips" | awk '/^169\.254\./ { print; exit }')"
    first_ip="$(printf '%s\n' "$ips" | awk 'NF { print; exit }')"

    if [ -n "$link_local" ]; then
        printf '%s\n' "$link_local"
    elif [ -n "$first_ip" ]; then
        printf '%s\n' "$first_ip"
    else
        printf '%s\n' "$host"
    fi
}

if [ "$CONFIGURE_LINUX_ETHERNET" = "1" ]; then
    configure_linux_ethernet || echo "WARNING: Ethernet configuration failed. Run with sudo or set CONFIGURE_LINUX_ETHERNET=0."
    echo
fi

RASPBERRY_IP="$(resolve_ipv4 "$RASPBERRY_HOST")"

echo
echo " Multimeter Web App - Quick Start"
echo
echo "Raspberry host: $RASPBERRY_HOST"
echo "Raspberry IP:   $RASPBERRY_IP"
echo

if [ "$START_RASPBERRY" = "1" ]; then
    echo "Starting Raspberry Pi camera stream over SSH..."
    echo "ssh $RASPBERRY_SSH_USER@$RASPBERRY_IP \"cd $RASPBERRY_SCRIPT_DIR; python3 $RASPBERRY_SCRIPT\""
    nohup ssh "$RASPBERRY_SSH_USER@$RASPBERRY_IP" "cd '$RASPBERRY_SCRIPT_DIR'; python3 '$RASPBERRY_SCRIPT'" \
        >"$RUN_DIR/raspberry.log" 2>&1 &
    echo "$!" >"$RUN_DIR/raspberry.pid"
    sleep 20
fi

echo "Starting Backend (Flask on :5000)..."
(
    cd "$SCRIPT_DIR/server"
    export CAMERA_STREAM_URL="http://$RASPBERRY_IP:8080/stream"
    export CAMERA_FPS_URL="http://$RASPBERRY_IP:8080/set_fps"
    exec python3 backend.py
) >"$RUN_DIR/backend.log" 2>&1 &
echo "$!" >"$RUN_DIR/backend.pid"

sleep 2

echo "Starting Frontend (React on :3000)..."
(
    cd "$SCRIPT_DIR/client"
    export VITE_STREAM_URL="http://$RASPBERRY_IP:8080/stream"
    export VITE_FRAME_URL="http://$RASPBERRY_IP:8080/frame.jpg"
    exec npm run dev
) >"$RUN_DIR/frontend.log" 2>&1 &
echo "$!" >"$RUN_DIR/frontend.pid"

echo
echo "Done!"
echo " - Raspberry: http://$RASPBERRY_IP:8080/stream"
echo " - Backend:  http://localhost:5000"
echo " - Frontend: http://localhost:3000"
echo
echo "Logs and PID files are in: $RUN_DIR"
echo "Run ./stop.sh from APP to stop the services."
