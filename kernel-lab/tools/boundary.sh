#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
project=$(cd "$(dirname "$0")/.." && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
for variant in original adaptive control_o2 adaptive_o2; do
    gcc -Wall -Wextra -Werror -O2 -std=gnu11 -fno-pie -no-pie "$project/tools/boundary.c" \
        "$project/bin/$variant/sort.o" -o "$tmp/check"
    printf '%s ' "$variant"
    "$tmp/check"
done
