"""Interactive official CLI authentication only. Never read provider credentials."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from app.workflow.engine import require
from .core import Hub

CLIENTS = {
    "codex": ("codex", ["login"], ["login","status"], "ChatGPT workspace", "/status"),
    "antigravity": ("agy", ["login"], ["login","--status"], "Google Antigravity", "/usage"),
    "opencode": ("opencode", ["auth","login"], ["auth","list"], "underlying provider", "/connect"),
}


def register(commands):
    select = commands.add_parser("connect")
    select.add_argument("client",choices=CLIENTS)
    select.add_argument("--login",action="store_true")
    commands.add_parser("connections")
    commands.add_parser("quota")
    commands.add_parser("budget")


def executable(name,folder):
    found = shutil.which(name)
    if not found:
        return None
    path = Path(found).resolve()
    if not path.is_file() or path.is_relative_to(folder) or path.stat().st_mode & 0o022:
        return None
    return str(path)


def auth(name,path,login):
    _,signin,status,_,_ = CLIENTS[name]
    require(sys.stdin.isatty() and sys.stderr.isatty(),"Interactive terminal required")
    print("CLI:",ascii(path), "·", " ".join(signin if login else status),file=sys.stderr)
    print("No model dispatch. Confirm executable by typing "+name,file=sys.stderr)
    require(input()==name,"Cancelled")
    env = {k:v for k,v in os.environ.items() if k in {
        "HOME","USER","LANG","TERM","DISPLAY","WAYLAND_DISPLAY","DBUS_SESSION_BUS_ADDRESS",
        "XDG_RUNTIME_DIR","XDG_CONFIG_HOME","XDG_DATA_HOME"}}
    env["PATH"] = os.pathsep.join((str(Path(path).parent),"/usr/local/bin","/usr/bin","/bin"))
    with tempfile.TemporaryDirectory(dir="/tmp") as cwd:
        if login:
            result = subprocess.run([path,*signin],env=env,cwd=cwd,stdout=sys.stderr)
            require(result.returncode==0,"Provider login did not complete")
        result = subprocess.run([path,*status],env=env,cwd=cwd,stdin=subprocess.DEVNULL,
                                capture_output=True,timeout=25)
    if name=="opencode":
        return "LIST_AVAILABLE_AUTH_UNVERIFIED" if result.returncode==0 else "UNKNOWN"
    if result.returncode:
        return "UNKNOWN"
    if name=="codex" and b"chatgpt" not in (result.stdout+result.stderr).lower():
        return "OTHER_AUTH_UNVERIFIED"
    return "SIGNED_IN"


def execute(root,project,folder,args):
    if args.command=="budget":
        hub = Hub(root,project)
        policy = hub.state()["policy"]
        return dict(daily_usd=policy["daily"],enabled=policy["enabled"],
                    remote_at_zero="BLOCKED",subscription_balance="UNKNOWN",
                    isolated_dispatch="REQUIRES_POLICY",cli_model_calls=False,paid_fallback=False if not policy["daily"] else "CHECK ROUTES")
    results = {}
    for name,(exe,_,_,pool,usage) in CLIENTS.items():
        if args.command=="connect" and args.client!=name:
            continue
        path = executable(exe,folder)
        state = "NOT_CHECKED" if path else "UNAVAILABLE"
        if args.command=="connect":
            require(path,"Install the official CLI outside this project: "+exe)
            state = auth(name,path,args.login)
        results[name] = dict(installed=bool(path),auth=state,quota="UNKNOWN",pool=pool,
                             inspect=usage,model_dispatch="BLOCKED",cost="UNKNOWN")
    return results
