#!/bin/busybox sh
# SPDX-License-Identifier: GPL-2.0-only
# Every write goes to a disposable, journaled guest filesystem.
set -eu
case "$1" in
    za_disk)
        /usr/bin/dd if=/drive/volume of=/data/full.img bs=4096 conv=fsync status=none ;;
    zb_sparse)
        /usr/bin/dd if=/drive/volume of=/data/holes.img bs=4096 conv=sparse,fsync status=none ;;
    zc_copy)
        /usr/bin/dd if=/drive/catalog of=/data/release.db bs=4096 conv=fsync status=none ;;
    zd_sql)
        python3.13 /drive/sql.py delete ;;
    ze_pack)
        /usr/bin/cp -a /fixture/project /data/project
        cd /data/project
        /usr/bin/git init --template=/empty -q -b main
        /usr/bin/git add .
        /usr/bin/git commit -qm initial
        /usr/bin/git repack -adq ;;
    *) exit 1 ;;
esac
/bin/busybox sync
