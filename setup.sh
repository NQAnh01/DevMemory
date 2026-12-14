#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
umask 077
docker compose version >/dev/null
mkdir -p vault/Projects data config models
if [[ ! -f .env ]]; then
    printf 'DM_UID=%s\nDM_GID=%s\nEMBEDDING_IDLE_TIMEOUT=120\n' "$(id -u)" "$(id -g)" > .env
fi
if [[ -L .env || ! -f .env ]]; then
    echo 'Cần tệp .env thông thường.' >&2
    exit 1
fi
chmod 600 .env
python3 - <<'PYCONFIG'
from pathlib import Path
import re, secrets
path = Path('.env')
text = path.read_text()
keys = set(re.findall(r"(?im)^\s*(?:export\s+)?(ROOT_USER|ROOT_PASSWORD|MCP_TOKEN)\s*=", text.upper()))
with path.open('a') as out:
    if not keys.intersection({'ROOT_USER','ROOT_PASSWORD'}):
        print('\nROOT_USER=root',file=out)
        print('ROOT_PASSWORD='+secrets.token_urlsafe(24), file=out)
        print('Đã tạo tài khoản root. Mở .env để lấy mật khẩu.')
    if 'MCP_TOKEN' not in keys:
        print('\nMCP_TOKEN='+secrets.token_hex(32),file=out)
        print('Đã tạo MCP_TOKEN trong .env. Cập nhật client MCP trước khi kết nối.')
PYCONFIG
if [[ ! -f config/projects.yaml ]]; then
    if [[ "$#" == 0 ]]; then
        cp config/projects.example.yaml config/projects.yaml
        echo "Sửa đường dẫn mẫu trong config/projects.yaml trước khi dùng memory_get_project."
    else
        python3 - "$@" <<'PY'
import sys,json,re
from pathlib import Path
name,*paths=sys.argv[1:]
if not re.fullmatch('[a-z0-9][a-z0-9_-]{0,63}',name) or not paths:
    sys.exit('Cú pháp: bash setup.sh ma-du-an /duong/dan [thu-muc-khac ...]')
roots=[Path(path).resolve(strict=True) for path in paths]
if not all(p.is_dir() for p in roots):
    sys.exit("Cần đường dẫn đến thư mục dự án.")
with open('config/projects.yaml','x') as f:
    print('projects:',file=f)
    print('  '+json.dumps(name)+':',file=f)
    print('    name: '+json.dumps(name),file=f)
    print('    roots: '+json.dumps([str(p) for p in roots],ensure_ascii=False),file=f)
PY
    fi
elif [[ "$#" != 0 ]]; then
    echo 'Đã có config/projects.yaml. Giữ nguyên cấu hình, hãy thêm dự án mới vào file này.'
fi
if [[ "${SKIP_MODEL:-0}" != 1 ]]; then
    python3 app/download.py
fi
docker compose up --build --force-recreate -d --wait --wait-timeout 120
echo "Dashboard http://127.0.0.1:8765/   MCP http://127.0.0.1:8765/mcp"
