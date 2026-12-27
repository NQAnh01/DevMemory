#!/usr/bin/env bash
if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    echo 'Dùng source ./stop.sh trong terminal Bash hiện tại.' >&2
    exit 2
fi

if [[ -z ${VIRTUAL_ENV:-} ]]; then
    echo 'Không có môi trường Python đang bật.'
elif [[ $VIRTUAL_ENV -ef "$(dirname -- "${BASH_SOURCE[0]}")/.venv312" ]] && declare -F deactivate >/dev/null; then
    deactivate
    echo 'Đã tắt môi trường Python của DevMemory.'
else
    echo 'Giữ nguyên môi trường khác hoặc môi trường thiếu lệnh deactivate.' >&2
    return 1
fi
