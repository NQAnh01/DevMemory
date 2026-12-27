#!/bin/bash
# Offline synthetic fixture only. Debian amd64, Python 3.13, local Docker.
set -euo pipefail
cd -- "$(dirname -- "$0")"
tar -chf - --mode='a+rX' --exclude='__pycache__' --exclude='*.pyc' qa.py \
    -C / usr/bin/python3 usr/lib/python3.13 lib64/ld-linux-x86-64.so.2 \
    lib/x86_64-linux-gnu/{libm.so.6,libz.so.1,libexpat.so.1,libc.so.6,libseccomp.so.2,libffi.so.8,libbz2.so.1.0,liblzma.so.5} |
    docker import --change='LABEL devagent.qa=1' -
