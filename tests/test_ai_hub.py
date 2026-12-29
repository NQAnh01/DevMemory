import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "ai_hub.py"
RULES = {p.name for p in (ROOT / "rules").glob("*.md")}
SKILLS = {p.parent.name for p in (ROOT / "skills").glob("*/SKILL.md")}


def run(home, *args):
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CONFIG_DIR", "CODEX_HOME")}
    env.update(HOME=str(home), USERPROFILE=str(home), PYTHONUTF8="1")
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], env=env, capture_output=True, text=True, encoding="utf-8"
    )


def test_installs_for_all_agents_and_is_repeatable(tmp_path):
    codex = tmp_path / ".codex/AGENTS.md"
    codex.parent.mkdir()
    codex.write_text("# Quy tắc của tôi\n", encoding="utf-8")
    assert run(tmp_path, "status").returncode == 1
    assert run(tmp_path, "install").returncode == 0
    assert run(tmp_path, "install").stdout.startswith("Đã cập nhật 0 mục")
    assert run(tmp_path, "status").returncode == 0
    assert {p.name for p in (tmp_path / ".claude/rules/ai-hub").iterdir()} == RULES
    for folder in (".claude/skills", ".agents/skills", ".gemini/config/skills"):
        assert {p.name for p in (tmp_path / folder).iterdir()} == SKILLS
    text = codex.read_text(encoding="utf-8")
    assert text.startswith("# Quy tắc của tôi") and text.count("doing task <request>") == 1
    # Antigravity giới hạn mỗi tệp rules 12.000 ký tự.
    assert len((tmp_path / ".gemini/GEMINI.md").read_text(encoding="utf-8")) < 12_000


def test_keeps_user_files(tmp_path):
    mine = tmp_path / ".claude/skills/fix-bug/SKILL.md"
    mine.parent.mkdir(parents=True)
    mine.write_text("của tôi", encoding="utf-8")
    result = run(tmp_path, "install")
    assert result.returncode == 1 and "fix-bug" in result.stdout
    edited = tmp_path / ".agents/skills/make-plan/SKILL.md"
    edited.write_text("đã sửa", encoding="utf-8")
    run(tmp_path, "install")
    run(tmp_path, "uninstall")
    assert mine.read_text(encoding="utf-8") == "của tôi"
    assert edited.read_text(encoding="utf-8") == "đã sửa"
    assert not (tmp_path / ".claude/skills/make-plan").exists()


def test_uninstall_restores_instruction_file(tmp_path):
    path = tmp_path / ".gemini/GEMINI.md"
    path.parent.mkdir()
    path.write_text("Trước\n", encoding="utf-8")
    run(tmp_path, "install", "--agent", "antigravity")
    assert not (tmp_path / ".claude").exists()
    path.write_text(path.read_text(encoding="utf-8") + "\nSau\n", encoding="utf-8")
    run(tmp_path, "uninstall")
    assert path.read_text(encoding="utf-8") == "Trước\n\nSau\n"


def test_updates_outdated_copy(tmp_path):
    import json

    run(tmp_path, "install")
    old = tmp_path / ".claude/rules/ai-hub/core.md"
    old.write_text("bản cũ", encoding="utf-8")
    sys.path.insert(0, str(SCRIPT.parent))
    from ai_hub import digest

    manifest = tmp_path / ".config/ai-hub/manifest.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data[str(old)] = digest(old)
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert run(tmp_path, "install").returncode == 0
    assert old.read_bytes() == (ROOT / "rules/core.md").read_bytes()


def test_impact_and_browser_skills_are_available_to_all_agents(tmp_path):
    result = run(tmp_path, "install")
    assert result.returncode == 0
    for root in (".claude/skills", ".agents/skills", ".gemini/config/skills"):
        folder = tmp_path / root
        for part in ("SKILL.md", "devagent.py", "workflow.py", "references/protocol.md", "references/roles.md"):
            assert (folder / "dev" / part).is_file()
        for name in ("impact-analysis", "playwright-skill", "test-task"):
            assert (folder / name / "SKILL.md").is_file()
        for item in ("run.js", "lib/helpers.js", "package-lock.json", "check.js", "LICENSE"):
            assert (folder / "playwright-skill" / item).is_file()
        assert not (folder / "playwright-skill/node_modules").exists()
        assert "playwright-skill" in (folder / "test-task/SKILL.md").read_text(encoding="utf-8")
    for name in (".claude/rules/ai-hub", ".codex/AGENTS.md", ".gemini/GEMINI.md"):
        path = tmp_path / name
        paths = path.glob("*.md") if path.is_dir() else [path]
        rules = "\n".join(p.read_text(encoding="utf-8") for p in paths)
        assert "impact-analysis" in rules and "playwright-skill" in rules
        assert "impact <change or symbol>" in rules and "test web <URL or flow>" in rules
    assert not (tmp_path / ".cache/ai-hub/playwright").exists()


def test_playwright_uses_one_runtime_and_status_never_installs(tmp_path, monkeypatch):
    import json
    import runpy

    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    hub = runpy.run_path(str(SCRIPT))
    monkeypatch.delenv("PW_EXECUTABLE_PATH", raising=False)
    monkeypatch.setattr("shutil.which", lambda name: name)
    calls = []

    def record(cmd, **kwargs):
        calls.append(cmd)
        if cmd[0] == "npm":
            cli = kwargs["cwd"] / "node_modules/playwright/cli.js"
            cli.parent.mkdir(parents=True)
            cli.touch()
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", record)
    hub["playwright"]("install")
    hub["playwright"]("install")
    lock = json.loads((ROOT / "skills/playwright-skill/package-lock.json").read_text())
    version = lock["packages"]["node_modules/playwright"]["version"]
    assert (tmp_path / ".cache/ai-hub/playwright" / version / "package-lock.json").is_file()
    assert len([c for c in calls if c[:2] == ["npm", "ci"] and "--ignore-scripts" in c]) == 1
    assert any(c[-2:] == ["install", "chromium"] for c in calls)
    calls.clear()
    monkeypatch.setenv("PW_EXECUTABLE_PATH", "/usr/bin/chromium")
    hub["playwright"]("install")
    assert all("install" not in c for c in calls)
    calls.clear()
    hub["playwright"]("status")
    assert all(c[0] == "node" for c in calls)
    assert calls[-1][-1] == "--check"


def standalone(home, command):
    return subprocess.run(
        [sys.executable, "-c", "import runpy,sys; hub=runpy.run_path(sys.argv[1]);"
         "sys.exit(int(hub[sys.argv[2]](['standalone'])))", str(SCRIPT), command],
        env={**{k: v for k, v in os.environ.items() if k != "CLAUDE_CONFIG_DIR"}, "HOME": str(home)},
        capture_output=True, text=True,
    )


def test_standalone_codex_and_antigravity(tmp_path):
    assert standalone(tmp_path, "install").returncode == 0
    root = tmp_path / ".agents/skills"
    names = {"dev", "dev-plan", "dev-review", "dev-status", "dev-settings"}
    assert {p.name for p in root.iterdir()} == names
    for name in names:
        body = (root / name / "SKILL.md").read_text()
        assert f"name: {name}\n" in body and "~/.devagent/skills/dev/references/standalone.md" in body
        assert "allow_implicit_invocation: false" in (root / name / "agents/openai.yaml").read_text()
        for folder in ("config/workflows", "antigravity/global_workflows"):
            assert (tmp_path / ".gemini" / folder / (name + ".md")).exists()
    assert standalone(tmp_path, "install").stdout.startswith("Đã cập nhật 0 mục")
    assert standalone(tmp_path, "status").returncode == 0
    custom = root / "dev-status/SKILL.md"
    custom.write_text("custom")
    assert standalone(tmp_path, "install").returncode == standalone(tmp_path, "status").returncode == 1
    assert run(tmp_path, "uninstall", "--agent", "standalone").returncode == 0
    assert custom.read_text() == "custom" and not (root / "dev").exists()


def test_standalone_respects_server_and_links(tmp_path):
    assert run(tmp_path, "install", "--agent", "codex").returncode == 0
    skills = tmp_path / ".agents/skills"
    server = skills / "dev/SKILL.md"
    previous = server.read_bytes()
    private = tmp_path / "private"
    private.mkdir()
    (skills / "dev-plan").symlink_to(private)
    result = standalone(tmp_path, "install")
    assert result.returncode == 1 and "dev-plan" in result.stdout
    assert run(tmp_path, "uninstall", "--agent", "standalone").returncode == 0
    assert previous == server.read_bytes() and not list(private.iterdir())


def test_standalone_claude_code(tmp_path):
    assert standalone(tmp_path, "install").returncode == 0
    root = tmp_path / ".claude/skills"
    names = {"dev", "dev-plan", "dev-review", "dev-status", "dev-settings"}
    assert {p.name for p in root.iterdir()} == names
    for name in names:
        body = (root / name / "SKILL.md").read_text()
        front = body.split("---\n")[1]
        assert f"name: {name}\n" in front and "disable-model-invocation: true\n" in front
        assert "~/.devagent/skills/dev/references/standalone.md" in body
        assert "${CLAUDE_PROJECT_DIR}" in body and "never script it" in body
        # Same instructions as the Codex skill, plus the Claude Code note.
        codex = (ROOT / "integrations/standalone/codex" / name / "SKILL.md").read_text()
        assert all(line in body for line in codex.split("---\n", 2)[2].splitlines())
        assert not (root / name / "agents").exists()
    assert standalone(tmp_path, "status").returncode == 0
    custom = root / "dev-plan/SKILL.md"
    custom.write_text("custom")
    assert standalone(tmp_path, "status").returncode == 1
    assert run(tmp_path, "uninstall", "--agent", "standalone").returncode == 0
    assert custom.read_text() == "custom" and not (root / "dev").exists()


def test_standalone_keeps_claude_server_skill(tmp_path):
    assert run(tmp_path, "install", "--agent", "claude").returncode == 0
    server = tmp_path / ".claude/skills/dev"
    assert (server / "references").is_dir()
    previous = (server / "SKILL.md").read_bytes()
    result = standalone(tmp_path, "install")
    assert result.returncode == 1 and str(server) in result.stdout
    assert (tmp_path / ".claude/skills/dev-plan/SKILL.md").exists()
    assert run(tmp_path, "uninstall", "--agent", "standalone").returncode == 0
    assert (server / "SKILL.md").read_bytes() == previous
    assert not (tmp_path / ".claude/skills/dev-plan").exists()


def test_standalone_skips_claude_config_outside_home(tmp_path):
    home, config = tmp_path / "home", tmp_path / "claude-config"
    home.mkdir()
    result = subprocess.run(
        [sys.executable, "-c", "import runpy,sys; hub=runpy.run_path(sys.argv[1]);"
         "sys.exit(int(hub['install'](['standalone'])))", str(SCRIPT)],
        env=dict(os.environ, HOME=str(home), CLAUDE_CONFIG_DIR=str(config)),
        capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    assert not config.exists() and (home / ".agents/skills/dev/SKILL.md").exists()
