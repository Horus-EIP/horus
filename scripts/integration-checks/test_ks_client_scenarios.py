"""Knowledge store scenarios against a live service: raw documents, files and /upload.

Deletion goes through ``DELETE /{doc_id}``, the route the web client uses, which
removes a document from the list, from search and from the disk.
``DELETE /file/{filename}`` only removes the stored file from the disk, so the
document stays listed and searchable; these checks do not rely on it.
"""

import asyncio
import os
import uuid

import httpx
import pytest

pytestmark = pytest.mark.requires_stack

BASE_URL = os.getenv("TEST_KS_URL", "http://localhost:8080")


async def _search_ids(client, query):
    resp = await client.get("/", params={"query": query})
    # The store answers 404 "No results found" when nothing matches (an empty store).
    if resp.status_code == 404 and "No results found" in resp.text:
        return []
    assert resp.status_code == 200, resp.text
    return [i.split(":")[0] for i in resp.json().get("ids", [[]])[0]]


async def test_knowledge_base_flow():
    """A raw document is added, found by its content, and gone once deleted."""
    doc_id = uuid.uuid4().hex
    token = f"ksprobe{doc_id[:10]}"
    doc_data = {
        "title": "Client Test Doc",
        "content": f"This is a unique content for client test {token}",
        "id": doc_id,
        "size": 100,
    }

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=60.0) as client:
        # 1. Add Document
        resp = await client.post("/", json=doc_data)
        assert resp.status_code == 200, f"Failed to add document: {resp.text}"
        try:
            # 2. Query Document (retry for an asynchronous index)
            for _ in range(10):
                if doc_id in await _search_ids(client, doc_data["content"]):
                    break
                await asyncio.sleep(0.5)
            else:
                pytest.fail(f"Document {doc_id} not found by its own content")
        finally:
            # 3. Delete Document
            resp = await client.delete(f"/{doc_id}")
        assert resp.status_code == 200, f"Failed to delete document: {resp.text}"
        assert doc_id not in await _search_ids(client, doc_data["content"])


async def test_file_flow():
    """A file is uploaded, listed, deleted; /upload returns its analysis and chunks."""
    filename = f"client_test_{uuid.uuid4()}.txt"
    content = b"This is a client test file."

    async with httpx.AsyncClient(base_url=BASE_URL, timeout=60.0) as client:
        # 1. Upload File (/file route)
        resp = await client.post("/file", files={"files": (filename, content, "text/plain")})
        assert resp.status_code == 200, f"Failed to upload file: {resp.text}"
        stored = resp.json()
        assert stored and stored[0]["filename"] == filename and stored[0]["doc_id"]
        doc_id = stored[0]["doc_id"]

        # 2. List Files
        resp = await client.get("/file")
        assert resp.status_code == 200, f"Failed to list files: {resp.text}"
        assert any(d["title"] == filename for d in resp.json()["documents"])

        # 3. Delete File
        resp = await client.delete(f"/{doc_id}")
        assert resp.status_code == 200, f"Failed to delete file: {resp.text}"
        resp = await client.get("/file")
        assert all(d["title"] != filename for d in resp.json()["documents"])

        # 4. Upload route (/upload): analysis and chunks in the answer
        upload_name = f"n2t9_{filename}"
        resp = await client.post("/upload", files={"file": (upload_name, content, "text/plain")})
        assert resp.status_code == 200, f"Upload failed: {resp.text}"
        data = resp.json()
        assert "auto_analysis" in data and "chunks" in data, data.keys()

        # Clean up what /upload stored, if it is listed
        listed = (await client.get("/file")).json()["documents"]
        for doc in listed:
            if doc["title"] == upload_name:
                await client.delete(f"/{doc['id']}")
