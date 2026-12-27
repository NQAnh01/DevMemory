#!/bin/bash
# Offline Debian amd64. Arguments: extracted PHP 7.4 usr tree and reviewed vendor directory.
set -euo pipefail
php=$(realpath "$1")
vendor=$(realpath "$2")
cd -- "$(dirname -- "$0")"
ext=$php/lib/php/20190902
libs=$php/lib/x86_64-linux-gnu
mapfile -t deps < <(LD_LIBRARY_PATH="$libs" ldd /usr/bin/python3 /usr/lib/python3.13/lib-dynload/*.so "$php/bin/php7.4" "$ext"/*.so | awk '$3 ~ /^\/usr\/|^\/lib\// {print substr($3,2)}' | sort -u)
tar -chf - --hard-dereference --mode='a+rX' --exclude='__pycache__' --exclude='*.pyc' --exclude='.git' \
    --transform="s|^${php#/}/bin/php7.4$|usr/bin/php|" --transform="s|^${vendor#/}|vendor|" \
    --transform="s|^${ext#/}|ext|" --transform="s|^${libs#/}|libs|" \
    php.py bootstrap.php -C / usr/bin/python3 usr/lib/python3.13 lib64/ld-linux-x86-64.so.2 \
    "${php#/}/bin/php7.4" "${vendor#/}" "${ext#/}" "${libs#/}" "${deps[@]}" |
    docker import --change='LABEL devagent.qa=phpunit' -
