#!/bin/sh
# Five direct ELF applications and one Linux socket policy. No compiler.
set -eu
cd "$(dirname "$0")"
case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) ;;
    *) echo 'The native examples require Linux x86-64.' >&2; exit 1 ;;
esac
sha256sum -c WRITERS.sha256
folder=$(mktemp -d "${TMPDIR:-/tmp}/proof-apps.XXXXXXXX")
trap 'rm -rf -- "$folder"' EXIT
for family in find sort http png pipe gate; do
    example=examples/$family
    echo
    cat "$example/prompt.txt"
    writer=./proof-apps
    input=input.txt
    answer=result.txt
    case "$family" in
        png) input=input.ppm; answer=result.png ;;
        pipe) writer=./proof-pipe; input=input.tsv; answer=output.tsv ;;
    esac
    "$writer" <"$example/prompt.txt" >"$folder/$family"
    if [ "$family" = gate ]; then
        cmp "$example/admit.cbpf" "$folder/$family"
        echo "Matched the 152-byte socket policy. No socket opened."
        continue
    fi
    cmp "$example/app" "$folder/$family"
    chmod 700 "$folder/$family"
    "$folder/$family" <"$example/$input" >"$folder/result"
    cmp "$example/$answer" "$folder/result"
    if [ "$family" = png ]; then
        echo "Matched the example PNG."
    else
        cat "$folder/result"
    fi
done
echo
echo "Five executable images, five outputs and one policy matched."
