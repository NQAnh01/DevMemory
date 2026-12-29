import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(home, *args):
    env = dict(os.environ, HOME=str(home))
    for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
        env.pop(name, None)
    return subprocess.run(
        [sys.executable, *args], cwd=ROOT, env=env, text=True, capture_output=True
    )


def test_migration_and_rollback(tmp_path):
    home = tmp_path / "user home"
    rules = home / ".gemini/GEMINI.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("User instructions\n")
    assert run(home, "scripts/ai_hub.py", "install").returncode == 0
    managed = home / ".agents/skills/analyze-task/SKILL.md"
    claude_legacy = home / ".claude/skills/analyze-task/SKILL.md"
    claude_dev = home / ".claude/skills/dev"
    assert claude_legacy.exists() and (claude_dev / "references").is_dir()
    edited = home / ".gemini/config/skills/grilling/SKILL.md"
    edited.write_text("My edits")
    legacy = rules.read_bytes()
    manifest = home / ".config/ai-hub/manifest.json"
    old = manifest.read_bytes()
    data = home / ".devagent/data/workflow.db"
    data.parent.mkdir(parents=True)
    data.write_bytes(b"untouched")
    venv = home / ".devagent/venv/pyvenv.cfg"
    venv.parent.mkdir()
    venv.write_text("previous runtime")
    preview = run(home, "scripts/reinstall_standalone.py", "--dry-run")
    assert preview.returncode == 0 and str(managed.parent) in preview.stdout
    assert not (manifest.parent / "backups").exists()
    assert rules.read_bytes() == legacy and managed.exists()

    # Simulate a failure after all files have been replaced, without networking.
    script = """
import sys
sys.path.insert(0, 'scripts')
import reinstall_standalone as migration
migration.hub.standalone_runtime = lambda _: None
migration.hub.subprocess.run = lambda *a,**kw: None
"""
    failure = run(
        home,
        "-c",
        script + "migration.hub.status=lambda _:True\nmigration.reinstall(False)",
    )
    assert failure.returncode != 0 and "khôi phục" in failure.stderr
    assert rules.read_bytes() == legacy and managed.exists()
    assert claude_legacy.exists() and (claude_dev / "references").is_dir()
    assert manifest.read_bytes() == old and venv.read_text() == "previous runtime"
    assert not (home / ".devagent/bin/devagent").exists()
    ok = run(home, "-c", script + "migration.reinstall(False)")
    assert ok.returncode == 0, ok.stderr
    assert not managed.exists() and edited.read_text() == "My edits"
    # Claude Code gets the Standalone skills in place of the server-mode ones.
    assert not claude_legacy.exists() and not (claude_dev / "references").exists()
    assert "disable-model-invocation: true" in (claude_dev / "SKILL.md").read_text()
    assert (home / ".claude/skills/dev-status/SKILL.md").exists()
    assert not (home / ".claude/rules/ai-hub").exists() or not list(
        (home / ".claude/rules/ai-hub").iterdir()
    )
    assert rules.read_text().strip() == "User instructions"
    assert data.read_bytes() == b"untouched"
    assert (home / ".gemini/config/workflows/dev-settings.md").exists()
    assert list(
        (manifest.parent / "backups").glob(
            "*/home/.agents/skills/analyze-task/SKILL.md"
        )
    )


def test_custom_workflow_and_symlink_are_preserved(tmp_path):
    path = tmp_path / ".gemini/config/workflows/dev.md"
    path.parent.mkdir(parents=True)
    path.write_text("custom")
    assert run(tmp_path, "scripts/reinstall_standalone.py", "--dry-run").returncode != 0
    assert path.read_text() == "custom"
    other = tmp_path / "other"
    path.rename(other)
    path.symlink_to(other)
    assert run(tmp_path, "scripts/reinstall_standalone.py", "--dry-run").returncode != 0
    assert path.is_symlink() and other.read_text() == "custom"


def test_compact_migration(tmp_path):
    folder = tmp_path / ".gemini/config/workflows"
    folder.mkdir(parents=True)
    old = folder / "dev-fix.md"
    old.write_text("old alias")
    custom = folder / "dev-test.md"
    custom.write_text("mine")
    profile = tmp_path / ".bashrc"
    profile.write_text("# personal\n")
    result = run(
        tmp_path,
        "-c",
        """
import sys,os
os.environ['SHELL']='/bin/bash'
sys.path.insert(0, 'scripts')
import reinstall_standalone as m
p=m.hub.GEMINI/'config/workflows/dev-fix.md'
m.hub.save({str(p):m.hub.digest(p)})
m.hub.standalone_runtime=lambda _:None
m.hub.subprocess.run=lambda *a,**kw:None
m.reinstall(False,True)
m.reinstall(False,True)
""",
    )
    assert result.returncode == 0, result.stderr
    assert not old.exists() and custom.read_text() == "mine"
    assert (
        profile.read_text().startswith("# personal")
        and profile.read_text().count(".devagent/bin") == 1
    )
    assert (tmp_path / ".devagent/source-path").read_text() == str(ROOT)


def test_custom_claude_skill_blocks_reinstall(tmp_path):
    path = tmp_path / ".claude/skills/dev/SKILL.md"
    path.parent.mkdir(parents=True)
    path.write_text("my own /dev")
    result = run(tmp_path, "scripts/reinstall_standalone.py", "--dry-run")
    assert result.returncode != 0 and str(path.parent) in result.stderr
    assert path.read_text() == "my own /dev"
