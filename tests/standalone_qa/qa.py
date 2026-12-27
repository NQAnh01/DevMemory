"""Offline arithmetic adapter. The controller owns the verdict and the case list."""
import json
import os
import sys


def observe(case):
    try:
        os.execv("/usr/bin/python3", ["python3", "-V"])
    except PermissionError:
        pass
    assert os.getuid() == 65534
    assert not os.access("/work/src/calc.py", os.W_OK)
    assert set(os.listdir("/work/src")) <= {"calc.py", "test_calc.py"}
    assert not os.getenv("DEVAGENT_KEY")
    assert not os.path.exists("/var/run/docker.sock")
    assert set(os.listdir("/sys/class/net")) == {"lo"}
    sys.path.insert(0, "/work/src")
    import calc
    if case["action"] == "legacy":
        assert case["input"] == "constant"
        return str(calc.legacy)
    if case["action"] == "reserve":
        initial, orders = json.loads(case["input"])
        state = {"stock": initial, "accepted": []}
        trace = []
        for order, qty in orders:
            calc.reserve(state, order, qty)
            trace.append([state["stock"], sorted(state["accepted"])])
        return json.dumps(trace, separators=(",", ":"))
    assert case["action"] == "add"
    return str(calc.add(*json.loads(case["input"])))
