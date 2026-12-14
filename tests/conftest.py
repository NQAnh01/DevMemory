import secrets

import pytest


@pytest.fixture(autouse=True)
def auth_env(monkeypatch):
    env = {
        "ROOT_USER": "owner",
        "ROOT_PASSWORD": secrets.token_hex(20),
        "MCP_TOKEN": secrets.token_hex(32),
        "USER1": "reader",
        "PASSWORD1": secrets.token_hex(20),
        "PROJECTS1": "a",
        "MCP_TOKEN1": secrets.token_hex(32),
        "USER12": "guest",
        "PASSWORD12": secrets.token_hex(20),
        "PUBLIC_ORIGIN": "",
    }
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    return env
