#!/usr/bin/env bash
# Load into the calling Bash session so activation persists.
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    echo 'Dùng source ./start.sh trong terminal Bash hiện tại.' >&2
    exit 2
fi

_devmemory_start() {
    local root env
    root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || return 1
    env="$root/.venv312"
    if [[ -n ${VIRTUAL_ENV:-} && ! $VIRTUAL_ENV -ef $env ]]; then
        echo 'Đang dùng môi trường khác. Hãy chạy deactivate trước.' >&2
        return 1
    fi
    if [[ ! -e $env && ! -L $env ]]; then
        python3.12 -m venv "$env" || return 1
    fi
    if [[ ! -r $env/bin/activate ]] || ! "$env/bin/python" -I -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))'; then
        echo 'Kiểm tra lại .venv312 và Python 3.12. Script không ghi đè môi trường cũ.' >&2
        return 1
    fi
    source "$env/bin/activate" || return 1
    printf 'DevMemory đang dùng %s\n' "$VIRTUAL_ENV/bin/python"
}

_devmemory_start || { unset -f _devmemory_start; return 1; }
unset -f _devmemory_start
