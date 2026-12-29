#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu
id=$1
cd /data
count=$(cat /fixture/count)
case "$id" in
    copy)
        /usr/bin/cp -a /fixture/project replica
        /usr/bin/diff -qr /fixture/project replica
        test "$(/usr/bin/find replica -type f | /usr/bin/wc -l)" -eq "$count"
        echo "CHECK $id $count" ;;
    archive)
        /usr/bin/tar -cf /tmp/project.tar tree
        /usr/bin/gzip -1 /tmp/project.tar
        mkdir unpacked
        /usr/bin/gzip -dc /tmp/project.tar.gz | /usr/bin/tar -C unpacked -xf -
        /usr/bin/diff -qr tree unpacked/tree
        echo "CHECK $id $count" ;;
    metadata)
        for n in $(seq 1 5); do
            /usr/bin/find tree -type f -printf '%s %i %p\n' > /tmp/list
            test "$(/usr/bin/wc -l < /tmp/list)" -eq "$count"
        done
        echo "CHECK $id $count" ;;
    du)
        for n in $(seq 1 5); do
            /usr/bin/du --apparent-size -ab tree > /tmp/du
            test "$(/usr/bin/wc -l < /tmp/du)" -gt "$count"
        done
        echo "CHECK $id $(tail -1 /tmp/du | cut -f1)" ;;
    grep)
        for n in $(seq 1 3); do
            /usr/bin/grep -r -h -F 'return ' tree > /tmp/hits
        done
        test "$(/usr/bin/wc -l < /tmp/hits)" -eq "$(cat /fixture/returns)"
        echo "CHECK $id $(/usr/bin/wc -l < /tmp/hits)" ;;
    gitindex)
        /usr/bin/cp -a /fixture/project index
        cd index
        /usr/bin/git init --template=/empty -q -b main
        /usr/bin/git add .
        /usr/bin/git commit -qm initial
        test -z "$(/usr/bin/git status --porcelain=v1)"
        test "$(/usr/bin/git ls-files | /usr/bin/wc -l)" -eq "$count"
        echo "CHECK $id $(/usr/bin/git rev-parse 'HEAD^{tree}')" ;;
    gitdiff)
        cd git
        for n in $(seq 1 4); do
            /usr/bin/git diff --no-ext-diff --numstat > /tmp/changed
            test "$(cat /tmp/changed)" = "$(printf '1\t0\tlib/string.c')"
        done
        echo "CHECK $id one-addition" ;;
    cc)
        cd cc
        /usr/bin/make --no-print-directory -s -j2 -f /bench/Build.mk
        ./unifdef -DLENS /fixture/in.c > /tmp/output.c || test $? -eq 1
        /usr/bin/cmp /tmp/output.c /fixture/out.c
        printf 'foo.o: /fixture/in.c /fixture/out.c\n' > foo.d
        ./fixdep foo.d foo.o cc > deps.mk
        /usr/bin/grep -q '^source_foo.o := /fixture/in.c' deps.mk
        echo "CHECK $id $(sha256sum fixdep unifdef | cut -c1-16 | tr '\n' '-')" ;;
    disk)
        /usr/bin/dd if=/dev/zero of=blob bs=65536 count=128 conv=fdatasync status=none
        test "$(/usr/bin/stat -c %s blob)" -eq 8388608
        /usr/bin/cmp -n 8388608 blob /dev/zero
        echo "CHECK $id 8388608" ;;
    pipes)
        cat /fixture/payload /fixture/payload /fixture/payload | /usr/bin/gzip -1 | /usr/bin/gzip -dc > /tmp/recovered
        cat /fixture/payload /fixture/payload /fixture/payload | /usr/bin/cmp - /tmp/recovered
        echo "CHECK $id $(/usr/bin/wc -c < /tmp/recovered)" ;;
    fork)
        for n in $(seq 1 40); do /bin/sh -c 'echo guest'; done > /tmp/children
        test "$(/usr/bin/grep -cx guest /tmp/children)" -eq 40
        echo "CHECK $id 40" ;;
    redis|redissync)
        p=8
        test "$id" != redissync || p=1
        mkdir -p /tmp/store
        redis-server --dir /tmp/store --bind 127.0.0.1 --port 6389 --save '' --loglevel warning > /tmp/server 2>&1 &
        daemon=$!
        trap 'kill "$daemon" 2>/dev/null || true' EXIT
        n=0
        until redis-cli -h 127.0.0.1 -p 6389 ping 2>/dev/null | /usr/bin/grep -q PONG; do
            n=$((n+1)); if test "$n" -gt 80; then cat /tmp/server; exit 1; fi
            sleep 0.02
        done
        redis-benchmark -h 127.0.0.1 -p 6389 -c 4 -n 512 -P "$p" -d 64 --csv -t set,get > /tmp/redis
        /usr/bin/grep -q SET /tmp/redis
        /usr/bin/grep -q GET /tmp/redis
        redis-cli -p 6389 SET verify data | /usr/bin/grep -qx OK
        test "$(redis-cli -p 6389 GET verify)" = data
        redis-cli -p 6389 INFO commandstats > /tmp/stats
        /usr/bin/grep -q 'cmdstat_get:calls=513,' /tmp/stats
        /usr/bin/grep -q 'cmdstat_set:calls=513,' /tmp/stats
        redis-cli -p 6389 SHUTDOWN NOSAVE
        wait "$daemon"
        trap - EXIT
        echo "CHECK $id 513+513" ;;
    http)
        /bin/busybox httpd -f -p 127.0.0.1:8080 -h /data &
        daemon=$!
        trap 'kill "$daemon" 2>/dev/null || true' EXIT
        python3.13 /bench/work.py http ;;
    ps|pidstat|iostat|free|nettools|netdev)
        for n in $(seq 1 8); do
            case $id in
                ps) /usr/bin/ps -eo pid,stat,comm,rss,etime > /tmp/utility
                    /usr/bin/grep -qw sleep /tmp/utility ;;
                pidstat) /usr/bin/pidstat -urd -p ALL > /tmp/utility
                    /usr/bin/grep -qw sleep /tmp/utility ;;
                iostat) /usr/bin/iostat -dx > /tmp/utility
                    /usr/bin/grep -qw vda /tmp/utility ;;
                free) /usr/bin/free -b > /tmp/utility
                    /usr/bin/grep -q '^Mem:' /tmp/utility
                    /usr/bin/vmstat -s > /tmp/utility
                    /usr/bin/grep -q 'total memory' /tmp/utility ;;
                nettools) /usr/bin/netstat -s > /tmp/utility
                    /usr/bin/grep -q '^Tcp:' /tmp/utility ;;
                netdev) /usr/bin/netstat -i > /tmp/utility
                    /usr/bin/grep -qw lo /tmp/utility ;;
            esac
        done
        echo "CHECK $id 8" ;;
    *) exec python3.13 /bench/work.py "$id" ;;
esac
