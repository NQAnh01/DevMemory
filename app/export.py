"""One UTF-8 Markdown document, streamed a note at a time."""

import json
import re

_KIND = {
    "bug": "bugSingle",
    "flow": "flowSingle",
    "architecture": "architecture",
    "rule": "ruleSingle",
}


def _label(value):
    """Keep metadata on a single line and out of Markdown syntax."""
    return re.sub(r"([\\`*_{\}\[\]<>!|#])", r"\\\1", " ".join(value.split()))


def markdown_report(ui, project, kind, status, total, rows):
    count = ui["oneNote" if total == 1 else "manyNotes"]
    kind_name = ui[_KIND[kind]] if kind else ui["allTypes"]
    status_name = ui[status] if status else ui["allStatuses"]
    yield (
        f"# DevMemory · {_label(project)}\n\n"
        f"{kind_name} · {status_name} · {total} {count}\n"
    )
    for i, row in enumerate(rows, 1):
        data = json.loads(row["payload"])
        lines = [
            "---",
            f"## {i}. {_label(row['title'])}",
            (
                f"{ui[_KIND[row['kind']]]} · {ui[row['status']]} · "
                f"{ui['moduleLabel']} `{data.get('module', 'shared')}` · {_label(row['updated'])}"
            ),
            f"**{ui['noteKey']}** `{row['key']}`",
            f"**{ui['features']}** "
            + (
                ", ".join(f"`{c}`" for c in data.get("feature_codes", []))
                or ui["unclassified"]
            ),
            data["body"],
        ]
        if data.get("evidence"):
            lines.extend([f"### {ui['proof']}", data["evidence"]])
        if data.get("files"):
            paths = "\n".join("- " + _label(path) for path in data["files"])
            lines.extend([f"### {ui['relatedFiles']}", paths])
        if data.get("revision"):
            lines.append(f"**{ui['revision']}** `{data['revision']}`")
        yield "\n" + "\n\n".join(lines) + "\n"
