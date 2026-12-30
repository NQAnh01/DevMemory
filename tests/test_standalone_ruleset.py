"""Shared rules apply everywhere. Project rules follow the projects they are attached to."""
from pathlib import Path
import shutil

import pytest

from standalone.hub import maintenance, ruleset
from standalone.hub.snapshot import snapshot

SOURCE = Path("rules/projects/ttd.yaml")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path/".devagent/rules").mkdir(parents=True)
    shutil.copy(SOURCE, tmp_path/".devagent/rules/ttd.yaml")
    for name in ("client", "api", "other"):
        (tmp_path/name).mkdir()
    return tmp_path


def inspect(root, path, before, after, grants=None):
    file = root/path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(before)
    _, files = snapshot(root)
    profile = maintenance.plan_profile(files, list(files), [path])
    return maintenance.inspect(files, {path: after}, {path: grants} if grants else {}, profile=profile)


def test_one_set_serves_many_projects_and_no_others(home):
    for name in ("client", "api"):
        ruleset.change(home/name, "ttd", True)
    assert [ruleset.active(home/n)["sets"] for n in ("client", "api", "other")] == [["ttd"], ["ttd"], []]
    item, = ruleset.overview(home/"other")
    assert item["projects"] == [str(home/"api"), str(home/"client")] and not item["active"]
    ruleset.change(home/"api", "ttd", False)
    assert ruleset.active(home/"api")["sets"] == [] and ruleset.active(home/"client")["sets"] == ["ttd"]


def test_projects_can_be_listed_in_the_file(home):
    file = home/".devagent/rules/ttd.yaml"
    file.write_text(file.read_text().replace("projects: []", f"projects: [Client, {home/'api'}]"))
    assert [ruleset.active(home/n)["sets"] for n in ("client", "api", "other")] == [["ttd"], ["ttd"], []]
    ruleset.change(home/"client", "ttd", False)
    assert ruleset.active(home/"client")["sets"] == []


def test_eloquent_rule_follows_the_project(home):
    ruleset.change(home/"api", "ttd", True)
    change = ("app/A.php", "<?php\nreturn Order::query();\n", "<?php\nreturn DB::table('orders');\n")
    with pytest.raises(ValueError, match="R24"):
        inspect(home/"api", *change)
    assert "access" in inspect(home/"other", *change)["app/A.php"]["signals"]


def test_number_input_rule(home):
    ruleset.change(home/"client", "ttd", True)
    old = '<template>\n  <input type="number" v-model="old">\n  <p>a</p>\n</template>\n'
    ui = {"ui": "Approved quantity field", "values": "Approved quantity field"}
    added = old.replace("<p>a</p>", '<el-input-number\n    v-model="qty"\n  />')
    with pytest.raises(ValueError, match="TTD-02"):
        inspect(home/"client", "Page.vue", old, added, ui)
    inspect(home/"client", "Page.vue", old, added.replace('v-model="qty"', 'v-model="qty" :min="0"'), ui)
    # Old code that nobody touched is not reported, and an approved exception is possible.
    inspect(home/"client", "Page.vue", old, old.replace(">a<", ">b<"), ui)
    inspect(home/"client", "Page.vue", old, added, dict(ui, **{"TTD-02": "Stock adjustment may be negative"}))
    inspect(home/"other", "Page.vue", old, added, ui)


def test_agent_reads_only_relevant_rules(home):
    ruleset.change(home/"client", "ttd", True)
    project = ruleset.active(home/"client")
    ids = lambda path: [r["id"] for r in ruleset.relevant(project, [path])["rules"]]
    assert ids("src/Page.vue") == ["TTD-01", "TTD-02", "TTD-04"]
    assert ids("app/Http/Requests/OrderRequest.php") == ["TTD-01", "TTD-03"]
    assert ids("README.md") == ["TTD-01"]
    assert "ttd" in ruleset.pointer(project) and ruleset.pointer(ruleset.active(home/"other")) is None


def test_agent_cannot_detach_rules(home, monkeypatch):
    import argparse
    ruleset.change(home/"client", "ttd", True)
    monkeypatch.setattr("sys.stdin", open("/dev/null"))
    with pytest.raises(ValueError, match="Manual terminal"):
        ruleset.execute(home/"client", argparse.Namespace(action="unuse", name="ttd"))
    assert ruleset.active(home/"client")["sets"] == ["ttd"]


@pytest.mark.parametrize("text", [
    "- list", "name: [", "other: 1", "enable: [everything]", "rules: [{id: bad, text: Some rule text}]",
    "rules: [{id: AB-01, text: short}]", "rules: [{id: AB-01, text: Some rule text, forbid: '('}]",
    "rules: [{id: AB-01, text: Some rule text, match: x}]",
    "rules: [{id: AB-01, text: Some rule text}, {id: AB-01, text: Some rule text}]",
])
def test_mistakes_are_reported(text):
    with pytest.raises(ValueError):
        ruleset.parse("x", text)


def test_plan_keeps_the_rules_it_was_made_with(home):
    ruleset.change(home/"client", "ttd", True)
    (home/"client/Page.vue").write_text("x\n")
    _, files = snapshot(home/"client")
    pinned = maintenance.plan_profile(files, list(files), ["Page.vue"])["project"]
    ruleset.change(home/"client", "ttd", False)
    _, files = snapshot(home/"client")
    assert pinned["sets"] == ["ttd"] and pinned != ruleset.relevant(files.project, ["Page.vue"])
