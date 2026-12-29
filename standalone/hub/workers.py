"""CLI worker transport. A login on the host is never a billing or egress grant."""
import json
import os
from pathlib import Path
import re
import stat
import time

from app.safety import clean
from app.workflow.engine import require
from .sandbox import docker

POLICY = Path("/etc/devagent/workers.json")
HEX = r"[a-f0-9]{64}"
NAME = r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}"


def trusted(pathname):
    # The infrastructure operator, not a project or a model, controls the policy.
    require(pathname.is_file() and pathname.resolve()==pathname, "BLOCKED: no trusted zero-cost policy")
    for path in (pathname,*pathname.parents):
        st = path.stat()
        require(st.st_uid==0 and not st.st_mode & 0o022, "Untrusted worker policy")
    with os.fdopen(os.open(pathname,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        st=os.fstat(f.fileno())
        require(stat.S_ISREG(st.st_mode) and st.st_uid==0 and st.st_nlink==1 and
                not st.st_mode & 0o022 and st.st_size<=65536,"Unsafe policy")
        return json.loads(f.read(65537))


def policy():
    raw=trusted(POLICY)
    require(isinstance(raw,dict) and set(raw)=={"profiles"} and isinstance(raw["profiles"],dict),
            "Invalid profiles")
    return raw["profiles"]


def profile(config, key, project):
    require(isinstance(key,str) and re.fullmatch(NAME,key) and key in config, "Unknown CLI profile")
    item=config[key]
    fields={"client","model","pool","image","network","project","expires","enforcement"}
    require(isinstance(item,dict) and set(item)==fields and item["project"]==project and
            item["enforcement"]=="provider-hard-zero-no-overage" and
            type(item["expires"]) is int and item["expires"]>time.time()+180 and
            item["client"] in ("codex","antigravity","opencode") and
            all(isinstance(item[k],str) for k in fields-{"expires"}) and
            re.fullmatch(NAME,item["pool"]) and re.fullmatch("sha256:"+HEX,item["image"]) and
            re.fullmatch(HEX,item["network"]) and
            re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,119}",item["model"]),
            "BLOCKED: scope, expiry or billing policy")
    if item["client"]=="opencode":
        require("/" in item["model"],"Pin provider/model")
    credits_guard(item)
    return item


def credits_guard(item):
    if item["client"]!="antigravity":
        return
    # A separately refreshed account-policy receipt, never a project flag or user login.
    evidence=trusted(POLICY.parent/"overage"/(item["pool"]+".json"))
    require(isinstance(evidence,dict) and evidence.get("useG1Credits") is False
            and all(evidence.get(k)==item[k] for k in ("pool","image","network","client"))
            and type(evidence.get("checked")) is int and 0<=time.time()-evidence["checked"]<300,
            "BLOCKED: Antigravity overage not verified off")


def command(item):
    model=item["model"]
    return {
        "codex":["/usr/local/bin/codex","exec","--json","--ephemeral","--ignore-user-config",
                 "--ignore-rules","--skip-git-repo-check","--sandbox","read-only","-m",model,"-"],
        "antigravity":["/usr/local/bin/agy","-p","Read the supplied stdin and return JSON only.",
                       "--output-format","json","--model",model],
        "opencode":["/usr/local/bin/opencode","run","--format","json","--model",model],
    }[item["client"]]


def invoke(item, prompt, nonce):
    image=item["image"]
    network=item["network"]
    info=json.loads(docker(["image","inspect",image]))[0]
    cfg=info["Config"]
    require(info["Id"]==image and not cfg.get("Volumes") and not cfg.get("Healthcheck")
            and (cfg.get("Labels") or {}).get("devagent.worker")==item["client"],
            "Unreviewed CLI image")
    net=json.loads(docker(["network","inspect",network]))[0]
    require(net["Id"]==network and net["Internal"] is True and net["Driver"]=="bridge"
            and (net.get("Labels") or {}).get("devagent.pool")==item["pool"],
            "Isolated provider gateway required")
    argv=command(item)
    opts=["create","-i","--name","devagent-cli-"+nonce,"--pull=never","--network",network,
          "--read-only","--cap-drop=ALL","--security-opt=no-new-privileges","--user=65534:65534",
          "--workdir=/work","--tmpfs=/work:rw,noexec,nosuid,nodev,size=64m,mode=1777",
          "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777","--env=HOME=/tmp",
          "--pids-limit=96","--memory=1g","--log-driver=none","--no-healthcheck",
          "--entrypoint",argv[0],image,*argv[1:]]
    cid=docker(opts,timeout=15).decode().strip()
    require(re.fullmatch(HEX,cid),"Missing container ID")
    result={}
    try:
        require(item["expires"]>time.time()+125,"Authorization expired")
        credits_guard(item)
        raw=docker(["start","-a","-i",cid],prompt.encode(),timeout=120,record=result)
        state=json.loads(docker(["inspect",cid]))[0]["State"]
        require(state["Status"]=="exited" and not state["OOMKilled"]
                and state["ExitCode"]==result["exit"],"Uncertain CLI outcome")
    finally:
        docker(["rm","-f",cid])
    require(not docker(["ps","-a","--filter","id="+cid,"--format","{{.ID}}"]).strip(),
            "Previous worker still present")
    return parse(item["client"],result["exit"],raw,item["model"]),cid


def parse(client, code, raw, model=None):
    # Never interpret text from a model, stderr, or a generic 429 as quota.
    rows=[json.loads(line) for line in raw.decode().splitlines() if line.strip()]
    require(rows and all(isinstance(row,dict) for row in rows),"Invalid CLI events")
    texts=[]
    usage={}
    finished=0
    for row in rows:
        require(not finished and (not model or row.get("model",model)==model),"Unexpected model or event")
        for data in (row,row.get("usage",{}),row.get("part",{})):
            require(isinstance(data,dict) and all(data.get(k,0)==0 for k in ("cost","cost_usd","total_cost_usd")),
                    "Unexpected cost")
        kind=row.get("type")
        if kind in ("error","turn.failed") or row.get("status")=="ERROR":
            error=row.get("error")
            require(code!=0 and not texts and not finished and isinstance(error,dict)
                    and set(row)<={"type","error","status","model","timestamp","sessionID"}
                    and set(error)<={"code","message","reset_at"}
                    and row is rows[-1],"Ambiguous CLI error")
            reason=error.get("code")
            if reason in ("usage_limit_reached","QUOTA_EXHAUSTED","quota_exceeded"):
                reset=error.get("reset_at")
                return dict(status="quota",reset=reset if type(reset) is int and time.time()<reset<2**63 else None)
            if reason in ("unauthenticated","UNAUTHENTICATED","login_required"):
                return dict(status="login",reset=None)
            raise ValueError("Unknown CLI error")
        if client=="codex":
            if kind=="item.completed":
                require(row["item"]["type"]=="agent_message","Unexpected worker tool")
                texts.append(row["item"]["text"])
            elif kind=="turn.completed":
                finished+=1
                usage=row.get("usage",{})
            else:
                require(kind in ("thread.started","turn.started"),"Unsupported Codex event")
        elif client=="antigravity":
            require(row.get("status")=="SUCCESS" and len(rows)==1,"Incomplete Antigravity reply")
            texts.append(row["response"])
            usage=row.get("usage",{})
            finished+=1
        elif client=="opencode":
            if kind=="text":
                texts.append(row["part"]["text"])
            elif kind=="step_finish":
                part=row["part"]
                require(part["reason"]=="stop" and part.get("cost")==0,"Unconfirmed free completion")
                finished+=1
                usage=part.get("tokens",{})
            else:
                require(kind=="step_start","Unsupported OpenCode event")
    require(code==0 and finished==1 and len(texts)==1 and isinstance(texts[0],str)
            and isinstance(usage,dict),"Incomplete CLI reply")
    def count(key):
        value=usage.get(key+"_tokens",usage.get(key))
        require(value is None or type(value) is int and 0<=value<10**10,"Invalid token count")
        return value
    return dict(status="ok",answer=clean(texts[0]),sent=count("input"),received=count("output"))
