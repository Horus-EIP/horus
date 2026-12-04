from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import file as file_mod

ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".csv", ".json", ".log"}


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(file_mod.router, prefix="/file")
    return TestClient(app)


def test_upload_openapi_documents_unsupported_type(client):
    response = client.get("/openapi.json")

    assert response.status_code == 200
    responses = response.json()["paths"]["/file"]["post"]["responses"]
    assert "415" in responses
    assert "application/json" in responses["200"]["content"]


@pytest.mark.parametrize("filename", ["test.exe", "test.zip", "no-extension"])
def test_unsupported_upload_is_refused_without_storing(client, fake_collection, tmp_path, filename):
    before_documents = client.get("/file").json()
    response = client.post(
        "/file",
        files=[("files", (filename, b"file content", "application/octet-stream"))],
    )

    assert response.status_code == 415
    detail = response.json()["detail"].lower()
    assert all(extension in detail for extension in ALLOWED_EXTENSIONS)
    assert client.get("/file").json() == before_documents
    assert not list((tmp_path / "documents").rglob("*"))
    assert not fake_collection.rows


def test_batch_with_unsupported_file_is_refused_before_any_file_is_stored(
    client, fake_collection, tmp_path, monkeypatch
):
    monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
    response = client.post(
        "/file",
        files=[
            ("files", ("valid.txt", b"valid content", "text/plain")),
            ("files", ("invalid.exe", b"invalid content", "application/octet-stream")),
        ],
    )

    assert response.status_code == 415
    assert client.get("/file").json()["documents"] == []
    assert not list((tmp_path / "documents").rglob("*"))
    assert not fake_collection.rows


@pytest.mark.parametrize("extension", sorted(ALLOWED_EXTENSIONS) + [".TXT"])
def test_supported_extensions_still_upload(client, monkeypatch, extension):
    monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="/tmp/document"))
    monkeypatch.setattr(
        file_mod, "extract_document", AsyncMock(return_value=file_mod.ExtractedText("text"))
    )
    monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
    store = AsyncMock()
    monkeypatch.setattr(file_mod, "store_file", store)
    monkeypatch.setattr(file_mod.os.path, "getsize", lambda path: 4)

    response = client.post(
        "/file",
        files=[("files", (f"document{extension}", b"text", "application/octet-stream"))],
    )

    assert response.status_code == 200
    assert response.json()[0]["doc_id"]
    store.assert_awaited_once()
