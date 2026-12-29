#!/bin/bash
# Optional offline fixture for Debian amd64 with local Node, Chromium and Playwright.
set -euo pipefail
cd -- "$(dirname -- "$0")"
node_path=$(node -p 'process.execPath')
pw=$(dirname "$(node -p 'require.resolve("playwright-core")')")
mapfile -t libs < <(ldd /usr/lib/python3.13/lib-dynload/*.so /usr/bin/python3 /usr/lib/chromium/chromium "$node_path" | awk '$3 ~ /^\// {print substr($3,2)}' | sort -u)
extra=()
label=playwright
if [[ $# == 1 ]]; then
    modules=$(realpath "$1")
    label=vue
    extra=(--transform="s|^${modules#/}|node_modules|" "${modules#/}")
fi
tar -chf - --hard-dereference --mode='a+rX' --exclude='__pycache__' --exclude='*.pyc' \
    --transform="s|^${node_path#/}$|usr/bin/node|" --transform="s|^${pw#/}|node_modules/playwright-core|" \
    ui.js -C / usr/bin/python3 usr/lib/python3.13 lib64/ld-linux-x86-64.so.2 \
    "${extra[@]}" "${node_path#/}" "${pw#/}" "${libs[@]}" usr/lib/chromium usr/share/fonts/truetype/dejavu etc/fonts |
    docker import --change="LABEL devagent.qa=$label" -
