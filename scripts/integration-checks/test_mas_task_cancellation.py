"""
Test Task Cancellation

This module tests the task cancellation workflow:
- Create a task
- Cancel the task
- Verify status update
- Verify error handling for invalid cancellations

Usage:
    python tests/mas/client_tests/test_task_cancellation.py
"""

import asyncio
import os

import httpx
import pytest

pytestmark = pytest.mark.requires_stack

BASE_URL = os.getenv("TEST_BASE_URL", "http://localhost:8000")
USERNAME = os.getenv("TEST_ADMIN_USER", "admin")
PASSWORD = os.getenv("TEST_ADMIN_PASS", "")


def bearer_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def login() -> str:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        r = await client.post(
            "/auth/token",
            data={"username": USERNAME, "password": PASSWORD},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert r.status_code == 200, f"Login as {USERNAME} failed: {r.status_code} {r.text}"
        return r.json()["access_token"]


async def setup_agent(headers: dict) -> str:
    async with httpx.AsyncClient(
        base_url=BASE_URL, headers=headers, timeout=10.0
    ) as client:
        # Register agent
        agent_data = {
            "name": "cancellation_test_agent",
            "skills": ["testing", "long_running"],
            "description": "Agent capable of executing long running tasks and testing",
        }

        # Check if agent exists and delete if so
        r = await client.get("/agents/details/")
        r.raise_for_status()
        agents = r.json()
        existing_id = next(
            (a["id"] for a in agents if a["name"] == "cancellation_test_agent"), None
        )
        if existing_id:
            await client.delete(f"/agents/unregister/{existing_id}")

        # Register new
        r = await client.post("/agents/register", json=agent_data)
        r.raise_for_status()
        return r.json()["agent_id"]


async def create_conversation(headers: dict) -> str:
    async with httpx.AsyncClient(
        base_url=BASE_URL, headers=headers, timeout=10.0
    ) as client:
        r = await client.post(
            "/conversations/create-conversation/", json={"name": "Cancellation Test"}
        )
        r.raise_for_status()
        return r.json()["conversation_id"]


async def test_cancellation_workflow():
    print("🚀 Starting Task Cancellation Test...")
    token = await login()
    headers = bearer_headers(token)

    agent_id = None
    try:
        agent_id = await setup_agent(headers)
        conv_id = await create_conversation(headers)

        async with httpx.AsyncClient(
            base_url=BASE_URL, headers=headers, timeout=30.0
        ) as client:
            # 1. Create a task
            print("\n1️⃣  Creating new task...")
            task_payload = {
                "demand": "Execute a long running task",
                "conversation_id": str(conv_id),
                "skills_required": ["testing"],
            }
            r = await client.post("/tasks/new_task/", json=task_payload)
            assert r.status_code == 202, f"Task creation failed: {r.status_code} {r.text}"
            task_id = r.json()["task_id"]
            print(f"✅ Task created: {task_id}")

            # 2. Cancel the task. A mock-AI worker may finish it first: then
            #    the cancellation is refused and the task keeps its final status.
            print(f"\n2️⃣  Canceling task {task_id}...")
            r = await client.patch(f"/tasks/task-cancel/{task_id}")
            assert r.status_code in (200, 400, 409), (
                f"Cancellation failed: {r.status_code} {r.text}"
            )
            first_cancel = r.status_code
            print(f"ℹ️  Cancellation response: {r.status_code} {r.text[:200]}")

            # 3. The task's status reflects it.
            r = await client.get(f"/tasks/{task_id}")
            assert r.status_code == 200, r.text
            status = r.json()["status"]
            if first_cancel == 200:
                assert status == "cancelled", f"Cancelled task has status {status}"
            else:
                assert status in ("completed", "failed", "cancelled"), status

            # 4. A second cancellation is refused, not an error.
            print("\n3️⃣  Attempting duplicate cancellation...")
            r = await client.patch(f"/tasks/task-cancel/{task_id}")
            print(f"ℹ️  Duplicate cancellation response: {r.status_code} {r.text[:200]}")
            assert r.status_code in (400, 409), (
                f"Duplicate cancellation: {r.status_code} {r.text}"
            )

    finally:
        if agent_id:
            async with httpx.AsyncClient(
                base_url=BASE_URL, headers=headers, timeout=10.0
            ) as client:
                await client.delete(f"/agents/unregister/{agent_id}")
                print("\n🧹 Cleanup: Agent unregistered")


if __name__ == "__main__":
    asyncio.run(test_cancellation_workflow())
