# SPDX-License-Identifier: GPL-2.0-only
# Append after the normal guest setup and invariant check. Counters are
# cumulative. Print only public aggregate counters inside this disposable VM.
snapshot() {
    sync
    echo "SAMPLE $1"
    for path in vmstat stat meminfo net/snmp net/netstat; do
        echo "COUNTERS $path"
        case "$path" in
            stat) grep -E '^(cpu |cpu0 |softirq )' "/proc/$path" ;;
            *) cat "/proc/$path" ;;
        esac
        echo "END_COUNTERS $path"
    done
}
snapshot initial
for id in copy disk cc; do
    /bin/sh /bench/job.sh "$id"
done
snapshot files
/bin/sh /bench/job.sh sqlwal
snapshot sqlite
for id in redis http udp; do
    /bin/sh /bench/job.sh "$id"
done
snapshot network
umount /data
echo SAMPLES_COMPLETE
trap - EXIT
/bin/busybox reboot -f
