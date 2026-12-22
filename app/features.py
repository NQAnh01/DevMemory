"""Project-scoped feature metadata. Never infer a label from a note's text or filename."""

import json
import re
from collections import Counter

import yaml

TAXONOMY = "shared-feature-taxonomy"
ROOTS = (
    "AUTH-COMMON",
    "MARKETING",
    "SPECIALIZE",
    "PURCHASING",
    "PLANNING",
    "MANUFACTURE-MPC",
    "WAREHOUSE",
    "PRODUCT-STORAGE",
    "ACCOUNTING",
    "DMS",
    "SUMMARY-QA",
    "HR",
    "INTEGRATION",
)
CODE = r"^[A-Z][A-Z0-9._-]{0,95}$"
PROOF = re.compile(
    r"(?:\b(?:GET|POST|PUT|DELETE|PATCH)\s+/\S+"
    r"|^route:\s+/[\w-]"
    r"|\b(?:routes?|controllers?|services?|models?)[/\\][\w-]+"
    r"|\b\w+(?:Controller|Service|Model)(?:\b|::)"
    r"|\b[\w-]+\.[cm]?jsx?\b)",
    re.IGNORECASE,
)


class InvalidFeature(ValueError):
    pass


def strings(value):
    if isinstance(value, str):
        value = re.split(r"[,;\n]|<br\s*/?>", value)
    if not isinstance(value, list):
        return []
    return [s.strip(" `") for s in value[:64] if isinstance(s, str) and s.strip(" `-")]


MENU = re.compile(
    r"(?:[-*]\s+)?(?:Nhóm|Group)\s*:?\s*([A-Z0-9-]+)\s*[,;]\s*"
    r"(?:chức năng|feature|menu)\s*:\s*(.+?)\s*[,;]\s*"
    r"(URL|Route)\s*:\s*(/\S+)\s*",
    re.IGNORECASE,
)
ROUTE = re.compile(r"/[a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*/?")


def entries(body):
    """Read the explicit feature list from the catalog note only."""
    for block in re.findall(
        r"^```(?:yaml|yml|json)\s*\n(.*?)^```",
        body,
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    ):
        try:
            data = yaml.safe_load(block)
        except (yaml.YAMLError, RecursionError, ValueError, OverflowError):
            continue
        if isinstance(data, dict):
            data = data.get("features")
        if isinstance(data, list):
            yield from (row for row in data if isinstance(row, dict))
    # Also accept an explicit Markdown table. No free-form filename matching.
    names = {
        "mã": "code",
        "mã chức năng": "code",
        "feature_code": "code",
        "cha": "parent",
        "nhóm": "parent",
        "nhóm chức năng": "parent",
        "group": "parent",
        "route client": "route",
        "mã cha": "parent",
        "parent_code": "parent",
        "chức năng cha": "parent",
        "feature code": "code",
        "client paths": "client",
        "api paths": "api",
        "đường dẫn client": "client",
        "đường dẫn api": "api",
        "tên": "name",
        "tên menu": "name",
        "tên chức năng": "name",
        "menu": "name",
        "menu name": "name",
        "url": "urls",
        "url client": "urls",
        "url màn hình": "urls",
        "chức năng": "name",
        "mô tả": "description",
        "bằng chứng": "evidence",
        "liên quan": "related",
        "frontend": "client",
        "backend": "api",
    }
    headers = []
    group = ""
    fenced = False
    for line in body.splitlines():
        line = line.strip()
        if line.startswith("```"):
            fenced = not fenced
            headers = []
            continue
        if fenced:
            continue
        if line.startswith("#"):
            heading = re.fullmatch(
                r"#+\s+(?:(?:Nhóm|Group)\s*:?\s*)?([A-Z0-9-]+)", line, re.IGNORECASE
            )
            group = heading[1].upper() if heading else ""
        match = MENU.fullmatch(line)
        if match:
            yield {
                "parent": match[1],
                "name": match[2].strip('"“” '),
                match[3].lower(): match[4],
            }
            headers = []
            continue
        if "|" not in line:
            headers = []
            continue
        fields = [cell.strip(" `") for cell in line.strip().strip("|").split("|")]
        keys = [names.get(c.lower(), c.lower()) for c in fields]
        if not headers and (
            "code" in keys or ("name" in keys and ("route" in keys or "urls" in keys))
        ):
            headers = keys
        elif (
            headers
            and len(fields) == len(headers)
            and not all(re.fullmatch(r":?-+:?", c) for c in fields)
        ):
            row = dict(zip(headers, fields, strict=True))
            if group in ROOTS and not row.get("code") and "parent" not in row:
                row["parent"] = group
            yield row


def catalog(db, project):
    notes = db.execute(
        "SELECT kind,status,payload FROM notes WHERE project=? AND key=? AND COALESCE(json_extract(payload,'$.module'),'shared')='shared'",
        (project, TAXONOMY),
    ).fetchall()
    base = {
        code: {
            "code": code,
            "parent": "",
            "name": "",
            "description": "",
            "client": [],
            "api": [],
            "evidence": [],
            "urls": [],
        }
        for code in ROOTS
    }
    result = {"features": base, "source": None, "state": "missing", "skipped": 0}
    if len(notes) != 1:
        if notes:
            result["state"] = "ambiguous"
        return result
    result.update(
        source=notes[0]["kind"],
        state="unreadable",
        verified=notes[0]["status"] == "verified",
    )
    seen = set()
    duplicates = set()
    for row in entries(json.loads(notes[0]["payload"])["body"]):
        parent = row.get("parent") or ""
        if not isinstance(parent, str):
            result["skipped"] += 1
            continue
        parent = "" if parent in ("-", "—") else parent.strip().upper()
        paths = {key: strings(row.get(key)) for key in ("client", "api", "evidence")}
        # Explicitly confirmed routes are evidence. Plain menu URLs alone are not.
        urls = strings(row.get("urls", row.get("url")))
        route = row.get("route")
        if isinstance(route, str) and ROUTE.fullmatch(route):
            if route not in urls:
                urls.insert(0, route)
            paths["evidence"].append("Route: " + route)
        code = row.get("code")
        if (
            not code
            and parent in ROOTS
            and isinstance(row.get("name"), str)
            and row["name"].strip()
            and len(urls) == 1
            and ROUTE.fullmatch(urls[0])
        ):
            code = parent + "." + urls[0].strip("/").replace("/", ".").upper()
        if not isinstance(code, str) or not re.fullmatch(CODE, code):
            result["skipped"] += 1
            continue
        if (code in ROOTS and parent) or (
            code not in ROOTS
            and (
                parent not in ROOTS
                or not any(PROOF.search(s) for values in paths.values() for s in values)
            )
        ):
            result["skipped"] += 1
            continue
        if code in seen:
            duplicates.add(code)
            result["skipped"] += 1
            continue
        seen.add(code)
        result["state"] = "ready"
        item = dict(code=code, parent=parent, urls=urls, **paths)
        for key in ("name", "description"):
            value = row.get(key, "")
            item[key] = value if isinstance(value, str) else ""
        item["related"] = strings(row.get("related"))
        base[code] = item
    for code in duplicates:
        if code not in ROOTS:
            base.pop(code, None)
    for code, item in base.items():
        item["related"] = sorted(
            {
                other
                for other in item.get("related", [])
                if other in base and other != code
            }
        )
    return result


def restrict(db, project, feature, module):
    """Safe to interpolate only the returned SQL, with values always bound."""
    clauses = []
    params = []
    if module:
        clauses.append("COALESCE(json_extract(payload,'$.module'),'shared')=?")
        params.append(module)
    if feature == "unclassified":
        clauses.append("COALESCE(json_array_length(payload,'$.feature_codes'),0)=0")
    elif feature:
        options = catalog(db, project)["features"]
        if feature not in options:
            raise InvalidFeature("Unknown feature")
        codes = [feature] + [
            code for code, item in options.items() if item["parent"] == feature
        ]
        clauses.append(
            "EXISTS (SELECT 1 FROM json_each(payload,'$.feature_codes') AS labels WHERE labels.value IN (SELECT value FROM json_each(?)))"
        )
        params.append(json.dumps(codes))
    return "".join(" AND " + c for c in clauses), tuple(params)


def overview(db, project):
    result = catalog(db, project)
    features = result["features"]
    counts = Counter()
    modules = {"client", "api", "shared"}
    paths = {
        code: {side: set(item[side]) for side in ("api", "client")}
        for code, item in features.items()
    }
    flows = {code: [] for code in features}
    review = []
    for row in db.execute(
        """SELECT kind,key,title,status,
        coalesce(json_extract(payload,'$.module'),'shared') module,
        coalesce(json_extract(payload,'$.feature_codes'),'[]') codes,
        coalesce(json_extract(payload,'$.files'),'[]') files
        FROM notes WHERE project=? ORDER BY updated DESC,id DESC""",
        (project,),
    ):
        codes = json.loads(row["codes"])
        modules.add(row["module"])
        counts["all"] += 1
        if not codes:
            counts["unclassified"] += 1
        if any(code not in features for code in codes):
            review.append(
                {
                    "kind": row["kind"],
                    "key": row["key"],
                    "title": row["title"],
                    "codes": codes,
                }
            )
        direct = {c for c in codes if c in features}
        parents = {features[c]["parent"] for c in direct if features[c]["parent"]}
        for code in direct | parents:
            counts[code] += 1
            if row["kind"] == "flow":
                flows[code].append(
                    {"title": row["title"], "key": row["key"], "status": row["status"]}
                )
            for path in json.loads(row["files"]):
                side = path.partition("/")[0]
                if side not in ("api", "client"):
                    side = row["module"]
                if side in ("api", "client"):
                    paths[code][side].add(path)
    for code, item in features.items():
        if item["parent"]:
            for side in ("api", "client"):
                paths[item["parent"]][side].update(item[side])
    for code, item in features.items():
        item.update(flows=flows[code], **{k: sorted(v) for k, v in paths[code].items()})
    return {
        **result,
        "features": list(features.values()),
        "counts": dict(counts),
        "modules": sorted(modules),
        "review": review,
    }


def review_markdown(db, project, name, issues, ui):
    """List missing or obsolete labels without disclosing the note bodies."""
    valid = catalog(db, project)["features"]
    sections = {ui["unclassified"]: [], ui["unavailableLabels"]: []}
    for kind, key, status, module, codes in db.execute(
        """SELECT kind,key,status,coalesce(json_extract(payload,'$.module'),'shared'),
        coalesce(json_extract(payload,'$.feature_codes'),'[]') FROM notes
        WHERE project=? ORDER BY kind,key""",
        (project,),
    ):
        codes = json.loads(codes)
        unknown = [code for code in codes if code not in valid]
        if codes and not unknown:
            continue
        section = ui["unavailableLabels"] if codes else ui["unclassified"]
        fields = [key, module, kind, status, ", ".join(unknown) or "—"]
        sections[section].append(
            "| " + " | ".join(f"`{value}`" for value in fields) + " |"
        )
    lines = [f"# {name} · {ui['featureReport']}", ""]
    for title, rows in sections.items():
        lines.extend([f"## {title} ({len(rows)})", ""])
        if rows:
            headings = [
                ui[k]
                for k in ("noteKey", "moduleLabel", "type", "status", "unknownCode")
            ]
            lines.extend(
                [
                    "| " + " | ".join(headings) + " |",
                    "| --- | --- | --- | --- | --- |",
                    *rows,
                    "",
                ]
            )
    if issues:
        lines.extend([f"## {ui['indexIssues']} ({len(issues)})", ""])
        for path in issues:
            safe = re.sub(r"[`\r\n]", " ", path)
            lines.append(f"- `{safe}`")
    return "\n".join(lines) + "\n"
