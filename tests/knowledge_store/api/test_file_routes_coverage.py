"""Coverage-focused contract tests for file.py route handlers.

Complements test_file_routes.py with the resolve/list/upload/delete success
paths, the title-matching helper, and the per-file error handling.
"""

from __future__ import annotations

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.routes import file as file_mod
from app.chroma_db.services import file_service


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(file_mod.router, prefix="/file")
    return TestClient(app)


class TestMatchStoredTitle:
    def test_match_variants(self):
        m = file_mod._match_stored_title
        assert m("report.pdf", "report.pdf") is True  # exact
        assert m("report", "report.pdf") is True  # same stem
        assert m("/a/b/report.pdf", "report.pdf") is True  # basename
        assert m("other", "report.pdf") is False  # no match
        assert m("", "report.pdf") is False  # empty guard


class TestResolve:
    def test_match_returns_combined_text(self, client, monkeypatch):
        getter = MagicMock(
            return_value={
                "ids": ["a", "b"],
                "documents": ["body A", "body B"],
                "metadatas": [{"title": "notes.txt"}, {"title": "other.txt"}],
            }
        )
        monkeypatch.setattr(file_service.knowledge_collection, "get", getter)
        r = client.get("/file/resolve", params={"name": "notes.txt"})
        assert r.status_code == 200
        body = r.json()
        assert body["matched_titles"] == ["notes.txt"]
        assert "body A" in body["text"]

    def test_no_match_returns_404(self, client, monkeypatch):
        monkeypatch.setattr(
            file_service.knowledge_collection,
            "get",
            MagicMock(
                return_value={
                    "ids": ["a"],
                    "documents": ["x"],
                    "metadatas": [{"title": "zzz.txt"}],
                }
            ),
        )
        r = client.get("/file/resolve", params={"name": "nope.txt"})
        assert r.status_code == 404

    def test_backend_error_returns_500_without_exception_details(self, client, monkeypatch):
        monkeypatch.setattr(
            file_service.knowledge_collection, "get", MagicMock(side_effect=RuntimeError("boom"))
        )
        r = client.get("/file/resolve", params={"name": "x"})
        assert r.status_code == 500
        assert "boom" not in r.text

    def test_document_text_backend_error_does_not_expose_exception(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "document_texts", MagicMock(side_effect=RuntimeError("boom")))
        r = client.get("/file/doc-id/text")
        assert r.status_code == 500
        assert "boom" not in r.text


class TestListFiles:
    def test_returns_documents(self, client, monkeypatch):
        getter = MagicMock(
            return_value={
                "ids": ["a"],
                "documents": ["the body text"],
                "metadatas": [
                    {
                        "title": "doc.pdf",
                        "size": 10,
                        "date": "2023",
                        "auto_summary": "sum",
                        "auto_category": "finance",
                        "auto_type": "report",
                        "confidence_score": 0.7,
                    }
                ],
            }
        )
        monkeypatch.setattr(file_service.knowledge_collection, "get", getter)
        r = client.get("/file")
        assert r.status_code == 200
        docs = r.json()["documents"]
        assert docs[0]["title"] == "doc.pdf"
        assert docs[0]["category"] == "finance"
        assert docs[0]["confidence_score"] == 0.7
        assert docs[0]["summary_is_excerpt"] is False

    def test_missing_summary_is_identified_as_an_excerpt(self, client, monkeypatch):
        monkeypatch.setattr(
            file_service.knowledge_collection,
            "get",
            MagicMock(
                return_value={
                    "ids": ["a"],
                    "documents": ["the body text"],
                    "metadatas": [{"title": "doc.pdf"}],
                }
            ),
        )

        doc = client.get("/file").json()["documents"][0]

        assert doc["summary"] == "the body text"
        assert doc["summary_is_excerpt"] is True

    def test_backend_error_returns_500_without_exception_details(self, client, monkeypatch):
        monkeypatch.setattr(
            file_service.knowledge_collection, "get", MagicMock(side_effect=RuntimeError("boom"))
        )
        r = client.get("/file")
        assert r.status_code == 500
        assert "boom" not in r.text


class TestUpload:
    def test_pdf_success(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="/tmp/x.pdf"))
        monkeypatch.setattr(file_mod, "pdf_pages", AsyncMock(return_value=["text"]))
        monkeypatch.setattr(
            file_mod._content_analyzer, "analyze", MagicMock(return_value={"auto_category": "c"})
        )
        monkeypatch.setattr(file_mod, "store_file", AsyncMock())
        monkeypatch.setattr(file_mod.os.path, "getsize", lambda p: 123)
        # POST "" takes `files: list[UploadFile]` → multipart field name is "files".
        r = client.post("/file", files=[("files", ("x.pdf", b"%PDF", "application/pdf"))])
        assert r.status_code == 200
        item = r.json()[0]
        assert item["filename"] == "x.pdf"
        assert item["doc_id"]

    def test_per_file_error_captured(self, client, monkeypatch, caplog):
        monkeypatch.setattr(
            file_mod, "save_file", AsyncMock(side_effect=OSError("private internal path"))
        )
        r = client.post("/file", files=[("files", ("x.pdf", b"%PDF", "application/pdf"))])
        assert r.status_code == 200
        assert r.json() == [{"filename": "x.pdf", "error": "Could not process the uploaded file."}]
        assert "private internal path" not in r.text
        assert "private internal path" in caplog.text

    def test_invalid_type_is_rejected_before_saving(self, client, monkeypatch):
        save_file = AsyncMock()
        monkeypatch.setattr(file_mod, "save_file", save_file)
        r = client.post(
            "/file/exe",
            params={"doc_id": "doc-1"},
            files={"file": ("doc.exe", b"x", "application/octet-stream")},
        )

        assert r.status_code == 400
        assert r.json()["detail"] == "Invalid file type"
        save_file.assert_not_awaited()

    def test_failed_file_does_not_stop_the_rest_of_the_batch(self, client, monkeypatch):
        save = AsyncMock(side_effect=[OSError("private error"), "/tmp/good.txt"])
        monkeypatch.setattr(file_mod, "save_file", save)
        monkeypatch.setattr(
            file_mod, "extract_document", AsyncMock(return_value=file_mod.ExtractedText("text"))
        )
        monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
        store = AsyncMock()
        monkeypatch.setattr(file_mod, "store_file", store)
        monkeypatch.setattr(file_mod.os.path, "getsize", lambda path: 4)
        response = client.post(
            "/file",
            files=[
                ("files", ("bad.txt", b"bad", "text/plain")),
                ("files", ("good.txt", b"good", "text/plain")),
            ],
        )
        assert response.status_code == 200
        failed, successful = response.json()
        assert failed == {"filename": "bad.txt", "error": "Could not process the uploaded file."}
        assert successful["filename"] == "good.txt" and successful["doc_id"]
        assert "private error" not in response.text
        store.assert_awaited_once()

    def test_upload_records_where_the_file_is_stored(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="documents/pdf/x.pdf"))
        monkeypatch.setattr(file_mod, "pdf_pages", AsyncMock(return_value=["text"]))
        monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
        store = AsyncMock()
        monkeypatch.setattr(file_mod, "store_file", store)
        monkeypatch.setattr(file_mod.os.path, "getsize", lambda p: 123)

        client.post("/file", files=[("files", ("x.pdf", b"%PDF", "application/pdf"))])

        assert store.await_args.kwargs["extra_metadata"] == {"stored_path": "documents/pdf/x.pdf"}


class TestUploadSizeLimit:
    """An oversized file gets a per-file `error` (HTTP 200); the others are still processed."""

    LIMIT = 10

    @pytest.fixture
    def stubs(self, monkeypatch):
        monkeypatch.setattr(file_mod, "UPLOAD_MAX_FILE_BYTES", self.LIMIT)
        save = AsyncMock(side_effect=lambda f, ext: f"documents/{ext}/{f.filename}")
        store = AsyncMock()
        monkeypatch.setattr(file_mod, "save_file", save)
        monkeypatch.setattr(file_mod, "store_file", store)
        monkeypatch.setattr(
            file_mod, "extract_document", AsyncMock(return_value=file_mod.ExtractedText("t"))
        )
        monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
        monkeypatch.setattr(file_mod.os.path, "getsize", lambda p: 5)
        return save, store

    @staticmethod
    def _part(name, size):
        return ("files", (name, b"x" * size, "text/plain"))

    def test_one_oversized_file_among_good_ones(self, client, stubs):
        save, store = stubs
        r = client.post(
            "/file",
            files=[self._part("a.txt", 5), self._part("big.txt", 11), self._part("b.txt", 10)],
        )
        assert r.status_code == 200
        a, big, b = r.json()
        assert a["filename"] == "a.txt" and a["doc_id"] and "error" not in a
        assert b["filename"] == "b.txt" and b["doc_id"] and "error" not in b
        assert big["filename"] == "big.txt"
        assert set(big) == {"filename", "error"}
        assert "too large" in big["error"] and "documents/" not in big["error"]
        assert [c.args[0].filename for c in save.await_args_list] == ["a.txt", "b.txt"]
        assert store.await_count == 2

    def test_all_files_oversized(self, client, stubs):
        save, store = stubs
        r = client.post("/file", files=[self._part("a.txt", 11), self._part("b.txt", 50)])
        assert r.status_code == 200
        assert [row["filename"] for row in r.json()] == ["a.txt", "b.txt"]
        assert all(set(row) == {"filename", "error"} for row in r.json())
        save.assert_not_awaited()
        store.assert_not_awaited()

    def test_single_oversized_upload(self, client, stubs):
        save, store = stubs
        r = client.post("/file", files=[self._part("big.txt", 11)])
        assert r.status_code == 200
        assert r.json() == [{"filename": "big.txt", "error": file_mod._too_large_message(11)}]
        save.assert_not_awaited()
        store.assert_not_awaited()

    def test_file_at_the_limit_is_processed(self, client, stubs):
        _, store = stubs
        r = client.post("/file", files=[self._part("ok.txt", self.LIMIT)])
        assert r.status_code == 200
        assert r.json()[0]["doc_id"]
        assert store.await_count == 1

    def test_normal_file_with_the_default_limit(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="documents/txt/n.txt"))
        monkeypatch.setattr(
            file_mod, "extract_document", AsyncMock(return_value=file_mod.ExtractedText("t"))
        )
        monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
        monkeypatch.setattr(file_mod, "store_file", AsyncMock())
        monkeypatch.setattr(file_mod.os.path, "getsize", lambda p: 3)
        assert file_mod.UPLOAD_MAX_FILE_BYTES == 20 * 1024 * 1024
        r = client.post("/file", files=[("files", ("n.txt", b"hello", "text/plain"))])
        assert r.status_code == 200
        assert r.json()[0]["doc_id"]


class TestDelete:
    def test_success(self, client, monkeypatch):
        monkeypatch.setattr(file_mod.os, "walk", lambda d: iter([("documents", [], ["foo.txt"])]))
        removed = {}
        monkeypatch.setattr(file_mod.os, "remove", lambda p: removed.setdefault("p", p))
        r = client.delete("/file/foo.txt")
        assert r.status_code == 200
        assert r.json() == {"msg": "foo.txt deleted"}
        assert Path(removed["p"]).name == "foo.txt"

    def test_missing_returns_404(self, client, monkeypatch):
        monkeypatch.setattr(file_mod.os, "walk", lambda d: iter([]))
        r = client.delete("/file/ghost.txt")
        assert r.status_code == 404

    @pytest.mark.asyncio
    async def test_delete_rejects_path_segments_before_searching(self, monkeypatch):
        walk = MagicMock()
        monkeypatch.setattr(file_mod.os, "walk", walk)

        with pytest.raises(HTTPException) as raised:
            await file_mod.delete_file("../outside.txt")

        assert raised.value.status_code == 400
        walk.assert_not_called()

    @pytest.mark.asyncio
    async def test_delete_rejects_symlink_targets_outside_documents(self, tmp_path, monkeypatch):
        documents = tmp_path / "documents"
        documents.mkdir()
        outside = tmp_path / "outside.txt"
        outside.write_text("outside", encoding="utf-8")
        (documents / "linked.txt").symlink_to(outside)
        monkeypatch.chdir(tmp_path)

        with pytest.raises(HTTPException) as raised:
            await file_mod.delete_file("linked.txt")

        assert raised.value.status_code == 400
        assert outside.read_text(encoding="utf-8") == "outside"


class TestUploadToText:
    def test_pdf_success(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="/tmp/x.pdf"))
        monkeypatch.setattr(file_mod, "pdf_pages", AsyncMock(return_value=["extracted"]))
        monkeypatch.setattr(
            file_mod._content_analyzer, "analyze", MagicMock(return_value={"auto_category": "c"})
        )
        monkeypatch.setattr(file_mod, "store_file", AsyncMock())
        monkeypatch.setattr(file_mod.os.path, "exists", lambda p: False)
        r = client.post(
            "/file/pdf",
            params={"doc_id": "d1"},
            files={"file": ("x.pdf", b"%PDF", "application/pdf")},
        )
        assert r.status_code == 200
        assert r.json()["text"] == "extracted\n"

    def test_upload_records_where_the_file_is_stored(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="documents/image/x.pdf"))
        monkeypatch.setattr(file_mod, "image_pdf_pages", AsyncMock(return_value=["scanned"]))
        monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
        store = AsyncMock()
        monkeypatch.setattr(file_mod, "store_file", store)
        monkeypatch.setattr(file_mod.os.path, "exists", lambda p: False)

        client.post(
            "/file/image",
            params={"doc_id": "d1"},
            files={"file": ("x.pdf", b"%PDF", "application/pdf")},
        )

        assert store.await_args.kwargs["extra_metadata"] == {"stored_path": "documents/image/x.pdf"}

    def test_invalid_type_returns_400(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="/tmp/x.bin"))
        r = client.post(
            "/file/exe",
            params={"doc_id": "d1"},
            files={"file": ("x.bin", b"x", "application/octet-stream")},
        )
        assert r.status_code == 400

    def test_docx_success(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="/tmp/x.docx"))
        monkeypatch.setattr(file_mod, "docx_to_text", AsyncMock(return_value="d"))
        monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
        monkeypatch.setattr(file_mod, "store_file", AsyncMock())
        monkeypatch.setattr(file_mod.os.path, "exists", lambda p: False)
        r = client.post(
            "/file/docx",
            params={"doc_id": "d1"},
            files={"file": ("x.docx", b"PK", "application/octet-stream")},
        )
        assert r.status_code == 200

    def test_image_success(self, client, monkeypatch):
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="/tmp/x.png"))
        monkeypatch.setattr(file_mod, "image_pdf_pages", AsyncMock(return_value=["ocr"]))
        monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
        monkeypatch.setattr(file_mod, "store_file", AsyncMock())
        monkeypatch.setattr(file_mod.os.path, "exists", lambda p: True)
        monkeypatch.setattr(file_mod.os.path, "getsize", lambda p: 9)
        r = client.post(
            "/file/image",
            params={"doc_id": "d2"},
            files={"file": ("x.png", b"\x89PNG", "image/png")},
        )
        assert r.status_code == 200
        assert r.json()["text"] == "ocr"


class TestUploadMoreFormats:
    """Supported and unsupported formats of the multi-file upload."""

    def _patch_common(self, monkeypatch):
        monkeypatch.setattr(file_mod._content_analyzer, "analyze", MagicMock(return_value={}))
        monkeypatch.setattr(file_mod, "store_file", AsyncMock())
        monkeypatch.setattr(file_mod.os.path, "getsize", lambda p: 5)

    def test_docx_branch(self, client, monkeypatch):
        self._patch_common(monkeypatch)
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value="/tmp/x.docx"))
        monkeypatch.setattr(file_mod, "docx_to_text", AsyncMock(return_value="text"))
        r = client.post("/file", files=[("files", ("x.docx", b"PK", "application/octet-stream"))])
        assert r.status_code == 200
        assert r.json()[0]["filename"] == "x.docx"

    def test_txt_branch(self, client, monkeypatch, tmp_path):
        self._patch_common(monkeypatch)
        p = tmp_path / "x.txt"
        p.write_text("plain text body")
        monkeypatch.setattr(file_mod, "save_file", AsyncMock(return_value=str(p)))
        r = client.post("/file", files=[("files", ("x.txt", b"plain text body", "text/plain"))])
        assert r.status_code == 200

    def test_unknown_extension_is_refused(self, client, monkeypatch):
        self._patch_common(monkeypatch)
        save = AsyncMock()
        monkeypatch.setattr(file_mod, "save_file", save)
        r = client.post("/file", files=[("files", ("x.bin", b"x", "application/octet-stream"))])
        assert r.status_code == 415
        save.assert_not_awaited()


class TestListEdges:
    def test_bad_metadata_and_long_text(self, client, monkeypatch):
        long_text = "x" * 500
        getter = MagicMock(
            return_value={
                "ids": ["a"],
                "documents": [long_text],
                "metadatas": [{"title": "d", "size": "notint", "confidence_score": "bad"}],
            }
        )
        monkeypatch.setattr(file_service.knowledge_collection, "get", getter)
        r = client.get("/file")
        assert r.status_code == 200
        doc = r.json()["documents"][0]
        assert doc["size"] == 0  # int("notint") → ValueError → 0
        assert doc["excerpt"].endswith("...")  # text > 400 chars → truncated
        assert "confidence_score" not in doc  # float("bad") → None → key omitted
