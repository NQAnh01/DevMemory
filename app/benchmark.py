"""Compare text returned by real MCP calls on an isolated, disposable project."""

import argparse
import json
import os
import re
import secrets
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

from fastapi.testclient import TestClient

from .auth import NUMBERED
from .context import DEFAULT_BUDGET, MAX_BUDGET, MIN_BUDGET, count
from .main import create_app
from .store import FOLDERS, Note, Store, slug

BASE = "http://127.0.0.1:8765"
# Each scenario contains a rule and a regression fact. These markers are scored
# only after retrieval. Neither the stored ranking nor the task sees the answers.
SCENARIOS = [
    (
        "WAREHOUSE",
        "nhập kho",
        "ReceiptService",
        "Khóa phiếu trước khi ghi số lượng",
        "Chặn nhập lặp bằng receipt_uuid",
        "Hai lần quét QR trên hai máy tạo hai bản ghi",
    ),
    (
        "MARKETING",
        "đổi giá",
        "PriceController",
        "Giá lưu theo từng dòng đơn",
        "Tra đúng mã price_line_id",
        "Một mặt hàng có hai mức giá bị ghi đè",
    ),
    (
        "ACCOUNTING",
        "hoàn tiền",
        "RefundService",
        "Chỉ hoàn phần còn lại sau đối soát",
        "Dùng khóa refund_request_id",
        "Hai webhook cùng đến khi giao dịch chưa kết thúc",
    ),
    (
        "PURCHASING",
        "duyệt mua",
        "ApprovalService",
        "Không duyệt phiếu do chính mình tạo",
        "Kiểm tra lại approver_id khi ghi",
        "Thay đổi vai trò sau khi tải màn hình",
    ),
]


def seed(store):
    cases = []
    for code, action, symbol, rule, fix, cause in SCENARIOS:
        feature = code.lower()
        path = f"api/{symbol}.php"
        details = [
            (
                "flow",
                "verified",
                f"Luồng {action}",
                f"Mở màn hình {action}, kiểm tra quyền và gửi yêu cầu tới {symbol}. Máy chủ kiểm tra các dòng và lưu trong một giao dịch. Sau khi thành công, giao diện nạp lại trạng thái mới, tính lại tổng và ghi thời điểm cập nhật. Khi lỗi thì trả chi tiết dòng và giữ bộ lọc cũ.",
                "Đã đối chiếu đường đi từ giao diện đến API.",
            ),
            (
                "rule",
                "verified",
                f"Quy tắc {action}",
                f"{rule}. Áp dụng cả khi {action} từ giao diện và từ tác vụ hàng loạt. Nếu kiểm tra không đạt, hủy giao dịch và trả mã lỗi nghiệp vụ để người dùng có thể sửa dữ liệu.",
                "Đã kiểm tra trường hợp hợp lệ và không hợp lệ.",
            ),
            (
                "bug",
                "fixed",
                f"Lỗi {action}",
                f"Khi thực hiện {action} người dùng thấy dữ liệu không đúng. Tái hiện trên hai cửa sổ dùng chung một bản ghi. Khi hai tác vụ đã hoàn tất, tải lại trang và so sánh từng dòng với dữ liệu đầu vào.\n\n## Nguyên nhân\n{cause}.\n\n## Cách sửa\n{fix}.",
                "Kiểm thử hồi quy với hai yêu cầu đồng thời và thao tác tuần tự.",
            ),
            (
                "architecture",
                "draft",
                f"Kiến trúc {action}",
                f"{symbol} xử lý yêu cầu {action}. Phần hiển thị sử dụng cùng API với biểu mẫu chi tiết. Sau khi giao dịch hoàn tất, hàng đợi riêng gửi thông báo. Cần xác minh cơ chế thử lại khi mất kết nối.",
                "",
            ),
        ]
        for kind, status, title, body, evidence in details:
            store.save(
                "bench",
                Note(
                    kind=kind,
                    key=feature + "-" + kind,
                    module="api",
                    title=title,
                    body=body,
                    status=status,
                    files=[path],
                    revision="ab125de",
                    evidence=evidence,
                    feature_codes=[code],
                ),
            )
        cases.append({"task": action, "feature": code, "expected": [rule, fix]})
        cases.append({"task": symbol, "expected": [rule, fix]})
    store.save(
        "bench",
        Note(
            kind="rule",
            key="round",
            title="Làm tròn",
            body="Dùng ROUND_HALF_UP.",
            feature_codes=["HR"],
        ),
    )
    cases.extend(
        [
            {"task": "ROUND_HALF_UP", "feature": "HR", "expected": ["ROUND_HALF_UP"]},
            {"task": "zzqnomatch8723", "feature": "DMS", "expected": []},
        ]
    )
    return cases


def seed_docs(store, markdown, holdout=False):
    """One real README section per note, headings as titles."""
    parts = re.split(r"(?m)^#{2,4} (.+)\n", markdown)
    for i in range(1, len(parts), 2):
        if parts[i + 1].strip():
            store.save(
                "bench",
                Note(
                    kind="architecture",
                    key=f"section-{i}",
                    title=parts[i],
                    body=parts[i + 1],
                ),
            )
    if holdout:
        return [
            {"task": "token cá nhân thời hạn", "expected": ["365 ngày"]},
            {"task": "Caddy proxy", "expected": ["X-Forwarded-Proto"]},
            {
                "task": "VS Code cấu hình MCP",
                "expected": ["MCP: Open User Configuration"],
            },
            {"task": "Railway volume", "expected": ["/storage", "một replica"]},
            {"task": "máy ít RAM", "expected": ["DM_DOWNLOAD_MODEL=0"]},
            {"task": "dữ liệu sao lưu nâng cấp", "expected": ["before-team-v1.tar.gz"]},
        ]
    return [
        {"task": "docker compose stop", "expected": ["docker compose stop"]},
        {"task": "DM_UID DM_GID", "expected": ["DM_UID", "DM_GID"]},
        {"task": "EMBEDDING_IDLE_TIMEOUT", "expected": ["120 giây"]},
        {"task": "RAILWAY_PUBLIC_DOMAIN", "expected": ["PUBLIC_ORIGIN"]},
        {"task": "stale revision", "expected": ["git diff --name-only"]},
        {"task": "MCP_TOKEN1", "expected": ["openssl rand -hex 32"]},
        {"task": "git pull", "expected": ["git pull --ff-only"]},
        {
            "task": "stock-duplicate",
            "expected": ["vault/Projects/erp/Bugs/stock-duplicate.md"],
        },
    ]


def copy_project(root, source):
    # Never open the user's SQLite database, credentials or application server.
    if (
        source.is_symlink()
        or source.resolve() != source.absolute()
        or not source.is_dir()
    ):
        raise ValueError("Missing or linked Vault folder")
    for folder in FOLDERS.values():
        if (source / folder).is_symlink():
            raise ValueError("Linked folder")
        target = root / "vault/Projects/bench" / folder
        target.mkdir(parents=True)
        for path in (source / folder).glob("*.md"):
            if path.is_symlink() or not path.is_file() or path.stat().st_size > 160000:
                raise ValueError("Invalid note file")
            shutil.copyfile(path, target / path.name)


def rpc(client, method, params):
    response = client.post(
        "/mcp", json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    )
    response.raise_for_status()
    result = response.json()["result"]
    if result.get("isError"):
        raise RuntimeError("MCP failed. Check task fields, project and feature.")
    return result


def measure(client, cases, budget, semantic):
    totals = {key: Counter() for key in ("search", "search+1", "search+3", "context")}
    samples = []
    for case in cases:
        task = case["task"]
        scope = {k: case[k] for k in ("feature", "module") if case.get(k)}

        def call(tool, **kwargs):
            args = dict(project="bench", **kwargs)
            ret = rpc(client, "tools/call", {"name": tool, "arguments": args})
            body = "\n".join(c["text"] for c in ret["content"])
            arg_cost = count(
                json.dumps(args, ensure_ascii=False, separators=(",", ":"))
            ) + count(tool)
            return body, arg_cost, ret.get("structuredContent")

        old = call("memory_search", query=task, semantic=semantic, **scope)
        details = [
            call("memory_get", kind=item["kind"], key=item["key"])
            for item in old[2]["items"][:3]
        ]
        new = call(
            "memory_get_context",
            task=task,
            max_tokens=budget,
            semantic=semantic,
            **scope,
        )
        if count(new[0]) > budget or new[2] is not None:
            raise RuntimeError("Budget exceeded or duplicate payload")
        if semantic and old[2]["items"] and old[2]["mode"] != "hybrid":
            raise RuntimeError("Semantic mode did not run")
        sample = {}
        for name, results in [
            ("search", [old]),
            ("search+1", [old, *details[:1]]),
            ("search+3", [old, *details]),
            ("context", [new]),
        ]:
            text = "\n".join(r[0] for r in results)
            expected = case.get("expected", [])
            tokens = sum(count(r[0]) for r in results)
            compact = sum(
                count(json.dumps(r[2], ensure_ascii=False, separators=(",", ":")))
                if r[2] is not None
                else count(r[0])
                for r in results
            )
            sample[name] = tokens
            totals[name].update(
                calls=len(results),
                text=tokens,
                compact=compact,
                args=sum(r[1] for r in results),
                facts=sum(f in text for f in expected),
                expected=len(expected),
            )
        samples.append(sample)
    for item in totals.values():
        item["text+args"] = item["text"] + item["args"]
        item["vs_compact_pct"] = round(
            100 * (1 - totals["context"]["text"] / item["compact"]), 1
        )
        item["reduction_vs_baseline_pct"] = round(
            100 * (1 - totals["context"]["text"] / item["text"]), 1
        )
    tools = rpc(client, "tools/list", {})["tools"]
    overhead = {
        t["name"]: count(json.dumps(t, ensure_ascii=False, separators=(",", ":")))
        for t in tools
        if t["name"]
        in ("memory_get_context", "memory_check_regression", "memory_checkpoint")
    }
    return {
        "cases": len(cases),
        "semantic": semantic,
        "budget": budget,
        "encoding": "cl100k_base",
        "totals": totals,
        "added_schema_tokens": overhead,
        "per_case_text": samples,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group()
    sources.add_argument(
        "--docs", action="store_true", help="Read the DevMemory README from stdin"
    )
    sources.add_argument(
        "--vault-project",
        help="Storage folder ID. Read a JSON array of task specifications from stdin.",
    )
    sources.add_argument(
        "--holdout",
        action="store_true",
        help="Independent queries on the same README from stdin",
    )
    parser.add_argument("--semantic", action="store_true")
    parser.add_argument("--max-tokens", type=int, default=DEFAULT_BUDGET)
    args = parser.parse_args()
    if not MIN_BUDGET <= args.max_tokens <= MAX_BUDGET:
        parser.error("Invalid token budget")
    for key in list(os.environ):
        if NUMBERED.fullmatch(key.upper()) or key == "DM_PROJECT_LABELS":
            del os.environ[key]
    token = secrets.token_hex(32)
    os.environ.update(
        ROOT_USER="bench",
        ROOT_PASSWORD=secrets.token_hex(32),
        MCP_TOKEN=token,
        PUBLIC_ORIGIN="",
    )
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        (root / "config").mkdir()
        (root / "config/projects.yaml").write_text(
            "projects:\n  bench: {name: Fixture, roots: []}\n"
        )
        if args.semantic:
            (root / "models").symlink_to(
                Path("models").resolve(), target_is_directory=True
            )
        if args.vault_project:
            copy_project(root, Path("vault/Projects") / slug(args.vault_project))
            cases = json.load(sys.stdin)
            if not isinstance(cases, list) or not cases:
                parser.error("Provide at least one task")
        store = Store(root)
        try:
            if args.docs or args.holdout:
                cases = seed_docs(store, sys.stdin.read(), args.holdout)
            elif not args.vault_project:
                cases = seed(store)
            if store.sync("bench"):
                raise ValueError("Fix unindexed notes first")
            if args.semantic:
                if store.encoder.state == "missing":
                    parser.error("E5 model missing")
                while store.index("bench"):
                    if store.encoder.state == "error":
                        raise RuntimeError("E5 indexing failed")
        finally:
            store.close()
        headers = {
            "Authorization": "Bearer " + token,
            "Accept": "application/json, text/event-stream",
        }
        with TestClient(create_app(root), base_url=BASE, headers=headers) as client:
            print(
                json.dumps(
                    measure(client, cases, args.max_tokens, args.semantic), indent=2
                )
            )


if __name__ == "__main__":
    main()
