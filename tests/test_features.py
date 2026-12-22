import pytest
from fastapi.testclient import TestClient

from app.features import ROOTS, TAXONOMY
from app.main import create_app
from app.store import Note, Store

CATALOG = """# Catalog
```yaml
features:
  - code: WAREHOUSE
    description: Stock control
    client: [client/js/stock.js]
    api: [api/routes/stock.php]
  - code: STOCK-IN
    parent: WAREHOUSE
    evidence: [POST /stock, api/StockController.php]
  - code: GUESSED
    parent: WAREHOUSE
    evidence: [spec.pdf]
```
"""
URL = "http://127.0.0.1:8765"
NOTE = {
    "module": "api",
    "kind": "flow",
    "key": "stock",
    "title": "Stock intake",
    "body": "Check stock",
    "status": "verified",
    "evidence": "Tests",
    "files": ["api/Models/Stock.php"],
    "revision": "abcdef0",
}


@pytest.fixture()
def site(tmp_path, auth_env):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/projects.yaml").write_text(
        "projects:\n  a: {name: Alpha, roots: [], id: ttd}\n  b: {name: Other, roots: []}"
    )
    s = Store(tmp_path)
    s.save("a", Note(kind="architecture", key=TAXONOMY, title="Catalog", body=CATALOG))
    s.save("a", Note(**NOTE, feature_codes=["WAREHOUSE", "STOCK-IN", "ACCOUNTING"]))
    s.save(
        "a",
        Note(
            kind="bug",
            key="test",
            title="Stock missing",
            body="Sample",
            module="client",
            status="open",
            feature_codes=["STOCK-IN"],
        ),
    )
    s.save(
        "a",
        Note(
            kind="rule",
            key="legacy",
            title="Warehouse",
            body="Chức năng: ACCOUNTING",
            files=["client/warehouse.js"],
        ),
    )
    s.close()
    with TestClient(create_app(tmp_path), base_url=URL, headers={"origin": URL}) as c:
        assert c.get("/features/ttd").status_code == 401
        c.post("/login", data={"username": "reader", "password": auth_env["PASSWORD1"]})
        yield c


def test_catalog_scope_and_export(site):
    assert site.get("/features/b").status_code == 403
    tree = site.get("/features/ttd").json()
    assert tree["skipped"] == 1
    assert tree["counts"] == {
        "all": 4,
        "WAREHOUSE": 2,
        "STOCK-IN": 2,
        "ACCOUNTING": 1,
        "unclassified": 2,
    }
    entries = {f["code"]: f for f in tree["features"]}
    assert set(entries) == set(ROOTS) | {"STOCK-IN"}
    assert entries["WAREHOUSE"]["description"] == "Stock control"
    assert entries["WAREHOUSE"]["flows"][0]["key"] == "stock"
    assert "api/Models/Stock.php" in entries["WAREHOUSE"]["api"]
    assert "client/warehouse.js" not in entries["WAREHOUSE"]["client"]
    filters = {
        "project": "ttd",
        "feature": "WAREHOUSE",
        "module": "api",
        "kind": "flow",
        "status": "verified",
        "query": "stock",
    }
    result = site.post("/search", json=filters).json()
    assert result["total"] == 1
    assert result["by_status"]["flow"] == {"draft": 0, "verified": 1}
    assert result["items"][0]["feature_codes"] == [
        "WAREHOUSE",
        "STOCK-IN",
        "ACCOUNTING",
    ]
    md = site.post("/export", json=filters).text
    assert "Check stock" in md and "STOCK-IN" in md and "Stock missing" not in md
    for feature, expected in [
        ("STOCK-IN", 2),
        ("ACCOUNTING", 1),
        ("unclassified", 2),
        (None, 4),
    ]:
        assert (
            site.post("/search", json={"project": "ttd", "feature": feature}).json()[
                "total"
            ]
            == expected
        )
    assert (
        site.post("/search", json={"project": "ttd", "query": "stock"}).json()["total"]
        == 3
    )


def test_create_and_edit(site):
    def save(note, expected=""):
        return site.post(
            "/notes", json={"project": "ttd", "note": note, "expected_hash": expected}
        )

    data = {**NOTE, "key": "new", "status": "draft", "feature_codes": ["GUESSED"]}
    assert save(data).status_code == 422
    data["feature_codes"] = ["STOCK-IN"]
    r = save(data)
    assert r.status_code == 200
    data.pop("feature_codes")
    data["title"] = "Updated"
    assert save(data, r.json()["hash"]).status_code == 200
    assert save(data, r.json()["hash"]).status_code == 409
    previous = site.get("/notes/ttd/flow/new").json()
    assert previous["feature_codes"] == ["STOCK-IN"]
    assert save({**data, "feature_codes": []}, previous["hash"]).status_code == 200
    assert not site.get("/notes/ttd/flow/new").json()["feature_codes"]
    old = site.get("/notes/ttd/flow/stock").json()
    assert save({**NOTE, "feature_codes": ["HR"]}, old["hash"]).status_code == 403


def test_legacy_relabel_preserves_bytes(tmp_path):
    s = Store(tmp_path)
    saved = s.save("demo", Note(**NOTE))
    path = s.vault / saved["path"]
    original = (
        path.read_text()
        .replace("feature_codes: []\n", "")
        .replace("module: api", "module: api  # private")
        .replace("Check stock", "  Check stock  \n\n")
        .replace("\n", "\r\n")
        .encode()
    )
    path.write_bytes(original)
    old = s.get("demo", "flow", "stock")
    assert path.read_bytes() == original
    assert old["feature_codes"] == []
    with s.db:
        s.db.execute("UPDATE chunks SET embedding=?", (b"unchanged",))
    s.save("demo", Note(**NOTE, feature_codes=["WAREHOUSE"]), old["hash"])
    assert s.db.execute("SELECT embedding FROM chunks").fetchone()[0] == b"unchanged"
    assert (
        s.search(
            "demo",
            "stock",
            "flow",
            False,
            feature="WAREHOUSE",
            module="api",
            status="verified",
        )["items"][0]["key"]
        == "stock"
    )
    assert not s.search(
        "demo",
        "stock",
        "flow",
        False,
        feature="WAREHOUSE",
        module="api",
        status="draft",
    )["items"]
    assert (
        path.read_bytes().replace(b'feature_codes: ["WAREHOUSE"]\r\n', b"") == original
    )
    new = s.get("demo", "flow", "stock")
    for key in [
        "module",
        "key",
        "body",
        "evidence",
        "status",
        "updated",
        "files",
        "revision",
    ]:
        assert old[key] == new[key]
    assert new["status"] == "verified"
    assert (
        s.search("demo", feature="WAREHOUSE", module="api")["items"][0]["key"]
        == "stock"
    )
    assert not s.search("demo", feature="unclassified")["items"]
    s.close()


def test_review(site):
    assert site.get("/features/b/review.md").status_code == 403
    review = site.get("/features/ttd/review.md")
    assert review.status_code == 200
    assert "ttd-feature-review.md" in review.headers["content-disposition"]
    assert "Unclassified (2)" in review.text
    assert "`legacy` | `shared` | `rule` | `draft`" in review.text
    assert "Chức năng" not in review.text
    assert "`stock`" not in review.text


def test_catalog_evidence_and_orphans(tmp_path):
    s = Store(tmp_path)
    assert s.feature_overview("demo")["state"] == "missing"
    note = Note(
        kind="architecture",
        key=TAXONOMY,
        title="Catalog",
        body="""| Mã | Mã cha | Tên | Mô tả | Bằng chứng |
| --- | --- | --- | --- | --- |
| COUNT | WAREHOUSE | Check | Test | InventoryController::show |
| FAKE | HR | Check | Test | Missing controller |
| CONFLICT | HR | Check | Test | POST /route |
| CONFLICT | ACCOUNTING | Check | Test | POST /route |
""",
    )
    saved = s.save("demo", note)
    assert {f["code"] for f in s.feature_overview("demo")["features"]} == set(ROOTS) | {
        "COUNT"
    }
    s.save("demo", Note(**NOTE, feature_codes=["COUNT"]))
    note.body = "No table"
    s.save("demo", note, saved["hash"])
    info = s.feature_overview("demo")
    assert info["state"] == "unreadable"
    assert info["review"][0]["codes"] == ["COUNT"]
    assert s.get("demo", "flow", "stock")["feature_codes"] == ["COUNT"]
    s.close()


def test_minimal_relabel_preserves_verified(tmp_path):
    s = Store(tmp_path)
    saved = s.save("demo", Note(**NOTE))
    partial = {k: NOTE[k] for k in ("kind", "title", "body", "key")}
    s.save("demo", Note(**partial, feature_codes=["HR"]), saved["hash"])
    updated = s.get("demo", "flow", "stock")
    assert updated["feature_codes"] == ["HR"]
    assert all(updated[k] == v for k, v in NOTE.items())
    s.close()


def test_menu_urls_do_not_assign_labels_or_prove_subfeatures(tmp_path):
    s = Store(tmp_path)
    note = Note(
        kind="architecture",
        key=TAXONOMY,
        title="Catalog",
        body="""| Mã | Mã cha | Tên menu | URL | Bằng chứng |
| --- | --- | --- | --- | --- |
| WAREHOUSE | | Kho | /stock | |
| COUNT | WAREHOUSE | Kiểm kê | `/stock/count` | StockController::count |
| UNKNOWN | WAREHOUSE | Chưa rõ | /stock/Service.js | |
""",
    )
    s.save("demo", note)
    s.save("demo", Note(**NOTE))
    info = s.feature_overview("demo")
    catalog = {row["code"]: row for row in info["features"]}
    assert catalog["WAREHOUSE"]["name"] == "Kho"
    assert catalog["COUNT"]["name"] == "Kiểm kê"
    assert catalog["COUNT"]["urls"] == ["/stock/count"]
    assert "UNKNOWN" not in catalog
    assert info["counts"] == {"all": 2, "unclassified": 2}
    s.close()


def test_menu_notation_and_route_scope(tmp_path):
    s = Store(tmp_path)
    note = Note(
        kind="architecture",
        key=TAXONOMY,
        title="Catalog",
        body="""# Screen list
Nhóm marketing, chức năng: "Đơn mẫu", Route: /sample
Group HR, Menu: "Staff", Route: /sample
Nhóm HR, chức năng: "Only a URL", URL: /unconfirmed
## WAREHOUSE
| Tên menu | Route |
| --- | --- |
| Ship | /stock/ship |
""",
    )
    s.save("demo", note)
    info = s.feature_overview("demo")
    rows = {f["code"]: f for f in info["features"]}
    assert rows["MARKETING.SAMPLE"]["name"] == "Đơn mẫu"
    assert rows["HR.SAMPLE"]["urls"] == ["/sample"]
    assert rows["WAREHOUSE.STOCK.SHIP"]["parent"] == "WAREHOUSE"
    assert "HR.UNCONFIRMED" not in rows
    assert info["skipped"] == 1
    s.save("demo", Note(**NOTE, feature_codes=["HR.SAMPLE"]))
    assert not s.search("demo", feature="MARKETING")["items"]
    assert len(s.search("demo", feature="HR")["items"]) == 1
    s.close()
