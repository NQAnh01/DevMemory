"""DevAgent CLI over the existing authenticated DevMemory MCP endpoint."""

import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def call(tool, arguments):
    endpoint = os.environ.get("DEVMEMORY_MCP_URL", "http://127.0.0.1:8765/mcp")
    token = os.environ.get("DEVMEMORY_MCP_TOKEN")
    url = urlsplit(endpoint)
    if (
        not token
        or url.username
        or not url.hostname
        or url.path != "/mcp"
        or url.query
        or url.fragment
    ):
        raise ValueError(
            "Set DEVMEMORY_MCP_TOKEN and a trusted DEVMEMORY_MCP_URL ending in /mcp"
        )
    if url.scheme != "https" and not (
        url.scheme == "http" and url.hostname in ("localhost", "127.0.0.1", "::1")
    ):
        raise ValueError("Use HTTPS outside loopback")
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": "workflow_" + tool, "arguments": arguments},
    }
    req = Request(
        endpoint,
        json.dumps(payload).encode(),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
            "Authorization": "Bearer " + token,
        },
    )
    with build_opener(NoRedirect()).open(req, timeout=20) as res:
        result = json.load(res).get("result", {})
    if result.get("isError") or "structuredContent" not in result:
        raise ValueError(
            "Request rejected. Check permissions, step, payload and current version."
        )
    return result["structuredContent"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "tool", choices=("start", "status", "history", "submit", "usage")
    )
    parser.add_argument("project")
    parser.add_argument("run", nargs="?")
    parser.add_argument("--compact", action="store_true")
    args = parser.parse_args()
    payload = {"project": args.project}
    if args.tool in ("submit", "start"):
        data = json.load(sys.stdin)
        if not isinstance(data, dict) or {"project", "run"}.intersection(data):
            parser.error("Expected a JSON object without project or run on stdin")
        payload.update(data)
    if args.compact and args.tool != "usage":
        payload["compact"] = True
    if args.tool in ("submit", "usage") and not args.run:
        parser.error("Expected run ID")
    if args.run:
        payload["run"] = args.run
    if args.tool == "history":
        payload["history"] = True
        args.tool = "status"
    print(json.dumps(call(args.tool, payload), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except HTTPError as exc:
        sys.exit(f"HTTP {exc.code}")
    except (ValueError, URLError, TimeoutError) as exc:
        sys.exit(str(exc))
