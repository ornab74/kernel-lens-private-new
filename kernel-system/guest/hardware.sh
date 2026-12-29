#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
# Run only under the private QEMU device fixture.
set -eu
name=$1
test -f /bench/device-fixture
test -d /sys/devices/pci0000:00
case "$name" in
  sata|scsi|usb)
    node=''
    for i in $(seq 1 80); do
        for dev in /sys/block/sd?; do
            test -e "$dev" || continue
            path=$(readlink -f "$dev")
            case "$path" in
              */usb*/*) kind=usb ;;
              */ata*/*) kind=sata ;;
              */virtio*/*) kind=scsi ;;
              *) continue ;;
            esac
            if test "$name" = "$kind";then
                node=/dev/$(basename "$dev")
                break
            fi
        done
        test -n "$node" && break
        sleep 0.1
    done
    if test -z "$node";then ls -l /sys/block; exit 1;fi
    fs=ext4
    if test "$name" = usb;then fs=vfat;fi
    mkdir -p /tmp/volume
    mount -t "$fs" -o noatime "$node" /tmp/volume
    cp /fixture/payload /tmp/volume/src.bin
    tar -C /data/tree -cf /tmp/volume/tree.tar .
    sync
    umount /tmp/volume
    mount -t "$fs" -o ro,noatime "$node" /tmp/volume
    cmp /fixture/payload /tmp/volume/src.bin
    mkdir -p "/tmp/check-$name"
    tar -C "/tmp/check-$name" -xf /tmp/volume/tree.tar
    diff -qr /data/tree "/tmp/check-$name"
    count=$(find "/tmp/check-$name" -type f |wc -l)
    test "$count" = "$(cat /fixture/count)"
    umount /tmp/volume
    echo "CHECK $name fs=$fs roundtrip=$count payload=2097152" ;;
  adapter)
    # There are exactly two guest interfaces on the same emulated hub.
    # They have no user, tap, bridge, or wireless network connection.
    mkdir -p /run/netns /tmp/internal
    a=$(cat /sys/class/net/eth0/address)
    b=$(cat /sys/class/net/eth1/address)
    case "$a/$b" in
      52:54:00:30:01:01/52:54:00:30:01:02) first=eth0; second=eth1 ;;
      52:54:00:30:01:02/52:54:00:30:01:01) first=eth1; second=eth0 ;;
      *) echo "Unexpected virtual device pair";exit 1 ;;
    esac
    echo "Virtual link $first $second"
    cp /fixture/payload /tmp/internal/payload
    /usr/bin/ip netns add receiver
    /usr/bin/ip link set "$second" netns receiver
    /usr/bin/ip addr add 192.0.2.1/30 dev "$first"
    /usr/bin/ip link set "$first" up
    /usr/bin/ip -n receiver link set lo up
    /usr/bin/ip -n receiver addr add 192.0.2.2/30 dev "$second"
    /usr/bin/ip -n receiver link set "$second" up
    /bin/busybox httpd -f -p 192.0.2.1:8020 -h /tmp/internal &
    server=$!
    sleep 1
    for i in 1 2;do
        /usr/bin/ip netns exec receiver /bin/busybox wget -T 15 -q -O "/tmp/reply$i" http://192.0.2.1:8020/payload
        cmp /fixture/payload "/tmp/reply$i"
    done
    kill "$server"
    wait "$server" || true
    /usr/bin/ip netns del receiver
    echo "CHECK adapter http=2 payload=4194304" ;;
  *) exit 2 ;;
esac
