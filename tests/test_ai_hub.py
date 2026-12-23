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
    assert text.startswith("# Quy tắc của tôi") and text.count("doing task <yêu cầu>") == 1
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
