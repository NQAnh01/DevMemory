import json

import pytest
from fastapi.testclient import TestClient

from app.cloud import prepare
from app.main import create_app
from app.store import Note, Store


def test_cloud_requires_volume_and_domain(tmp_path):
    with pytest.raises(ValueError, match="volume"):
        prepare({})
    with pytest.raises(ValueError, match="domain"):
        prepare({"RAILWAY_VOLUME_MOUNT_PATH": str(tmp_path)})


def test_cloud_restart_and_health(tmp_path, monkeypatch):
    env = {
        "RAILWAY_VOLUME_MOUNT_PATH": str(tmp_path),
        "RAILWAY_PUBLIC_DOMAIN": "demo.example.org",
        "DM_PROJECTS_JSON": json.dumps({"erp": {"name": "ERP", "roots": ["/erp/api"]}}),
    }
    root = prepare(env)
    monkeypatch.setenv("PUBLIC_ORIGIN", env["PUBLIC_ORIGIN"])
    assert env["PUBLIC_ORIGIN"] == "https://demo.example.org"
    before = Store(root)
    try:
        assert before.identify("/erp/api") == "erp"
        before.save("erp", Note(kind="flow", key="test", title="Flow", body="Private"))
    finally:
        before.close()
    del env["DM_PROJECTS_JSON"]
    after = Store(prepare(env))
    try:
        assert after.get("erp", "flow", "test")["body"] == "Private"
    finally:
        after.close()
    with TestClient(
        create_app(root), base_url=env["PUBLIC_ORIGIN"], follow_redirects=False
    ) as client:
        headers = {"Host": "healthcheck.railway.app"}
        assert client.get("/health", headers=headers).json() == {"status": "ok"}
        assert client.get("/", headers=headers).status_code == 403
        assert client.get("/").status_code == 303
        assert client.get("/notes/erp/flow/test").status_code == 401
