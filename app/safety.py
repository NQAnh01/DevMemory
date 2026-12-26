import re

SECRET = re.compile(
    r"(?i)\bdm_[\w-]{40,}|-----BEGIN [^\n]*PRIVATE KEY|\b(?:gh[pousr]_|github_pat_|sk-)[\w-]{16,}|\b(?:password|api_key|access_token|secret)\s*[:=]\s*\S+|\bbearer\s+[\w.-]{12,}|\w+://[^\s/]+:[^\s/]+@"
)


def clean(text):
    if SECRET.search(text) or "\x00" in text:
        raise ValueError(
            "Nội dung có thể chứa thông tin bí mật hoặc ký tự không hợp lệ."
        )
    return text
