"""Terminal settings and detached per-project jobs, without a listening socket."""

import getpass
import os
import subprocess
import sys
import uuid
from pathlib import Path

from app.workflow.engine import require

from .core import CODERS, ROLES, TYPESAFE, Hub
from .gateway import discover, invoke


def choose(label, items):
    print(label)
    for index, (_, name) in enumerate(items, 1):
        print(f"  {index}. {name}")
    n = int(input("Chọn > "))
    require(1 <= n <= len(items), "Lựa chọn không hợp lệ")
    return items[n - 1][0]


def add_model(hub, mid="", old=None):
    presets = {
        "jev": TYPESAFE,
        "fpt": "https://token-api.fpt.ai/v1",
        "opencode": "https://opencode.ai/zen/v1",
        "openrouter": "https://openrouter.ai/api/v1",
        "ollama": "http://127.0.0.1:11434/v1",
        "openai": "https://api.openai.com/v1",
    }
    base = input(
        "Base URL hoặc fpt, opencode, openrouter, ollama, openai, jev > "
    ).strip()
    base = presets.get(base.lower(), base)
    model = input("Model ID > ").strip() or ("jev-latest" if base == TYPESAFE else "")
    name = input("Tên provider > ").strip()
    free = input("Đã xác nhận miễn phí? [y/N] > ").lower() == "y"
    price = (
        {}
        if free
        else {
            "input": float(input("USD/1M input > ")),
            "output": float(input("USD/1M output > ")),
        }
    )
    env = input(
        "Tên biến DEVAGENT_* / TYPESAFE_API_KEY, Enter để dùng keyring hoặc không cần khóa > "
    ).strip()
    secret = ""
    if not env and input("Lưu API key vào keyring? [y/N] > ").lower() == "y":
        require(sys.stdin.isatty(), "Cần terminal riêng để nhập khóa")
        secret = getpass.getpass("API key > ")
        require(secret, "Thiếu khóa")
    if old:
        price.update(
            rpm=int(input("Requests/phút > ") or old["rpm"]),
            limit=int(input("Output tối đa > ") or old["limit"]),
        )
        if (
            input(
                "Sửa model sẽ gỡ phân công cũ trên các dự án. Xác nhận? [y/N] > "
            ).lower()
            != "y"
        ):
            return
    hub.change(
        "save",
        dict(
            id=mid,
            model=dict(name=name, base=base, model=model, free=free, env=env, **price),
            secret=secret,
        ),
    )


def settings(root, project, folder):
    hub = Hub(root, project)
    advanced = False
    while True:
        state = hub.state()
        models = state["models"]
        policy = state["policy"]
        routes = policy["routes"]
        choices = [
            (k, f"{m['name']} · {m['model']} · {'Free' if m['free'] else 'Paid'}")
            for k, m in models.items()
        ]
        chat = [x for x in choices if models[x[0]]["base"] != TYPESAFE]
        print(
            f"\nDevAgent · {folder.name} · {'Hybrid' if policy['enabled'] else 'Native'} · ${state['spent']:.5f} / ${policy['daily']:g} UTC"
        )
        for role, pair in routes.items():
            print(
                role,
                " / ".join(
                    models[x]["model"] if x else "IDE"
                    for x in pair[: 2 if role in CODERS else 1]
                ),
            )
        print(
            "1 Native IDE   2 Hybrid miễn phí   3 Tùy chỉnh   4 Thêm model   5 Chạy nền   0 Thoát"
        )
        if advanced:
            print(
                "a Gán vai trò   b Ngân sách   c Jev   d Test API   e Tìm model   f Xóa model   g Quay lại\nh Sửa model   i Lịch sử API"
            )
        try:
            op = input("> ").strip()
            if op == "0":
                return
            if op in ("3", "g"):
                advanced = op == "3"
                continue
            if op == "4":
                add_model(hub)
                continue
            if op == "i":
                for call in state["calls"][:20]:
                    print(
                        call["role"],
                        call["model"],
                        call["status"],
                        call["sent"],
                        call["received"],
                        f"${call['cost']:.6f}",
                    )
                continue
            if op in ("d", "e", "f", "h"):
                require(choices, "Chưa có model")
                mid = choose("Model", choices)
                if op == "h":
                    print(
                        "Nhập lại cấu hình. Để trống khóa để giữ khóa trong keyring nếu URL không đổi."
                    )
                    add_model(hub, mid, models[mid])
                elif op == "f":
                    if input("Xóa trên mọi dự án? [y/N] > ").lower() == "y":
                        hub.change("delete", {"id": mid})
                elif op == "e":
                    print(discover(hub, mid))
                elif input("Gọi API thật, có thể tính phí? [y/N] > ").lower() == "y":
                    print(
                        invoke(
                            hub, mid, models[mid], "probe", 'Return exactly {"ok":true}'
                        )
                    )
                continue
            if op == "1":
                policy["enabled"] = False
            elif op == "2":
                mid = (
                    choose(
                        "Chọn model miễn phí cho code dễ. Các vai trò khác dùng IDE.",
                        [x for x in chat if models[x[0]]["free"]],
                    )
                    if any(models[k]["free"] for k, _ in chat)
                    else None
                )
                require(mid, "Hãy thêm model miễn phí trước")
                print("Thay cấu hình dự án, tắt Jev và đặt ngân sách bằng 0.")
                policy = dict(
                    enabled=True, jev="", routes={r: [mid, ""] for r in CODERS}, daily=0
                )
            elif op == "a":
                role = choose("Vai trò", [(r, r) for r in ROLES])
                options = [("", "Native IDE"), *chat]
                first = choose("Model mặc định / code dễ", options)
                second = (
                    choose("Code khó / dự phòng khi hết quota", options)
                    if role in CODERS
                    else ""
                )
                routes[role] = [first, second]
                policy["enabled"] = True
            elif op == "5":
                require(chat, "Hãy thêm model API trước")
                mid = choose(
                    "Gán một model cho Analyst, Planner, Developer và Reviewer. Tắt Jev.",
                    chat,
                )
                policy["enabled"] = True
                policy["jev"] = ""
                for role in ("analyst", "planner", "reviewer", "developer"):
                    routes[role] = [mid, mid if role == "developer" else ""]
                if not models[mid]["free"] and not policy["daily"]:
                    policy["daily"] = float(
                        input("Giới hạn USD/ngày cho model trả phí > ")
                    )
            elif op == "b":
                policy["daily"] = float(input("Giới hạn USD/ngày, 0 chỉ miễn phí > "))
            elif op == "c":
                policy["jev"] = choose(
                    "Chọn Jev cho code",
                    [
                        ("", "Tắt"),
                        *(x for x in choices if models[x[0]]["base"] == TYPESAFE),
                    ],
                )
            else:
                continue
            if (
                input(
                    "Lưu cho dự án này? Model được gán có thể nhận dữ liệu dự án. [y/N] > "
                ).lower()
                == "y"
            ):
                hub.change("policy", policy)
        except ValueError as exc:
            print(exc)


def launch(root, project):
    job = root / "jobs" / project / uuid.uuid4().hex
    job.mkdir(parents=True, mode=0o700)
    argv = sys.argv[1:]
    argv.remove("--background")
    with (job / "log").open("x") as out:
        proc = subprocess.Popen(
            [sys.executable, "-I", str(Path(sys.argv[0]).resolve()), *argv],
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=out,
            start_new_session=True,
            env={**os.environ, "DEVAGENT_JOB_ID": job.name},
        )
    print(f"Đã khởi chạy PID {proc.pid} · devagent jobs\nLog: {job / 'log'}")


def jobs(root, project):
    directory = root / "jobs" / project
    for job in sorted(
        directory.glob("*/log"), key=lambda p: p.stat().st_mtime, reverse=True
    )[:20]:
        status = job.parent / "status"
        print(
            job.parent.name,
            status.read_text() if status.is_file() else "Chưa có kết quả",
            job,
        )


def run_job(root, project, fn):
    ident = os.environ.pop("DEVAGENT_JOB_ID", "")
    if not ident:
        return fn()
    require(uuid.UUID(ident).hex == ident, "Invalid job ID")
    path = root / "jobs" / project / ident / "status"
    path.write_text(f"Running · PID {os.getpid()}")
    try:
        result = fn()
    except BaseException:
        path.write_text("Failed · xem log")
        raise
    path.write_text("Completed · " + result["patch"])
    return result
