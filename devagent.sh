#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "$0")"
case "${1:-install}" in
  update)
    if [[ $(git branch --show-current) != feature/agents || -n $(git status --porcelain) ]]; then
      echo 'Cập nhật cần checkout feature/agents sạch. Không thay đổi source.' >&2
      exit 1
    fi
    git pull --ff-only origin feature/agents
    exec ./devagent.sh install
    ;;
  install)
    for py in python3.12 python3.11 python3; do
      if "$py" -I -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
        exec "$py" scripts/reinstall_standalone.py --compact "${@:2}"
      fi
    done
    echo 'Cần Python 3.11+ và venv hoặc uv.' >&2
    exit 1
    ;;
  *) echo 'Dùng ./devagent.sh install [--dry-run] hoặc ./devagent.sh update' >&2; exit 2 ;;
esac
