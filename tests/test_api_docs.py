"""The docs pages must not send visitors to third-party servers."""

import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api_docs import register_docs


@pytest.fixture
def docs_client():
    app = FastAPI(title="Docs Test", docs_url=None, redoc_url=None)
    register_docs(app)
    return TestClient(app)


def test_main_app_uses_self_hosted_docs():
    # main.py connects to the database on import, so check its source instead.
    source = (Path(__file__).parent.parent / "main.py").read_text(encoding="utf-8")
    assert "docs_url=None, redoc_url=None" in source
    assert "register_docs(app)" in source


@pytest.mark.parametrize("path", ["/docs", "/redoc"])
def test_docs_pages_only_load_local_files(docs_client, path):
    page = docs_client.get(path)
    assert page.status_code == 200
    assert not re.findall(r"(?:https?:)?//[\w.-]+\.\w+", page.text)

    urls = re.findall(r'(?:src|href)="([^"]+)"', page.text)
    assert urls
    for url in urls:
        assert docs_client.get(url).status_code == 200, url


def test_docs_fonts_are_self_hosted(docs_client):
    css = docs_client.get("/docs-assets/fonts.css").text
    files = re.findall(r"url\(\./([^)]+)\)", css)
    assert len(files) == css.count("@font-face") == 12
    for name in files:
        assert docs_client.get(f"/docs-assets/{name}").status_code == 200, name


def test_docs_scripts_do_not_call_home(docs_client):
    assert "cdn.redoc.ly" not in docs_client.get("/docs-assets/redoc.standalone.js").text
    assert '"validatorUrl": null' in docs_client.get("/docs").text
