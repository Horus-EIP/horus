"""MAS end to end against a live server: agents, conversations, tasks and the WebSocket.

A new task is routed by MAS to a worker agent of the stack; only that agent may
submit its result. The checks below register their own agents, see that they
cannot answer a task routed elsewhere, and follow the task to its completion.
"""

import asyncio
import os
import uuid

import httpx
import pytest
import pytest_asyncio
from websockets.asyncio.client import connect

pytestmark = pytest.mark.requires_stack

# Configuration
BASE_URL = os.getenv("TEST_BASE_URL", "http://localhost:8000")
WS_BASE_URL = os.getenv("TEST_WS_BASE_URL", "ws://localhost:8000")
USERNAME = os.getenv("TEST_ADMIN_USER", "admin")
PASSWORD = os.getenv("TEST_ADMIN_PASS", "")
FINAL_STATUSES = ("completed", "failed", "cancelled")


@pytest_asyncio.fixture
async def authenticated_client():
    """An HTTP client logged in as the admin, and its token."""
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        response = await client.post(
            "/auth/token",
            data={"username": USERNAME, "password": PASSWORD},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert response.status_code == 200, (
            f"Login as {USERNAME} failed: {response.status_code} {response.text}"
        )
        token = response.json()["access_token"]
        client.headers.update({"Authorization": f"Bearer {token}"})
        yield client, token


async def _register_agent(client, name, skills, description):
    """Register ``name`` afresh (an earlier run may have left it) and return (id, key)."""
    agent_data = {"name": name, "skills": skills, "description": description}
    resp = await client.post("/agents/register", json=agent_data)
    if resp.status_code == 409:
        resp = await client.get("/agents/details/")
        assert resp.status_code == 200, resp.text
        existing = next(a["id"] for a in resp.json() if a["name"] == name)
        del_resp = await client.delete(f"/agents/unregister/{existing}")
        assert del_resp.status_code == 200, del_resp.text
        resp = await client.post("/agents/register", json=agent_data)
    assert resp.status_code == 200, f"Register {name}: {resp.status_code} {resp.text}"
    return resp.json()["agent_id"], resp.json()["api_key"]


async def _wait_for_final_status(client, task_id, timeout=180.0):
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    while True:
        resp = await client.get(f"/tasks/{task_id}")
        assert resp.status_code == 200, resp.text
        task = resp.json()
        if task["status"] in FINAL_STATUSES:
            return task
        assert loop.time() < deadline, f"Task {task_id} still {task['status']} after {timeout:.0f}s"
        await asyncio.sleep(1.0)


async def test_agent_registration_and_task_flow(authenticated_client):
    """
    Integration test for the full agent lifecycle:
    1. Register Agents
    2. Create Conversation
    3. Create Task
    4. A result from an agent the task is not assigned to is refused
    5. The worker agent completes the task; the history holds the answer
    """
    client, token = authenticated_client
    suffix = uuid.uuid4().hex[:6]

    # 1. Register Agents
    agent1_id, agent1_key = await _register_agent(
        client, f"test_agent_math_{suffix}", ["math", "calculation"], "Integration test math agent"
    )
    agent2_id, _ = await _register_agent(
        client, f"test_agent_trans_{suffix}", ["translation"], "Integration test translation agent"
    )
    conv_id = None
    try:
        # 2. Create Conversation
        resp = await client.post(
            "/conversations/create-conversation/",
            json={"name": "Integration Test Conversation"},
        )
        assert resp.status_code == 200, resp.text
        conv_id = str(resp.json()["conversation_id"])

        # 3. Create Task
        task_payload = {
            "demand": "Calculate sqrt(16) and translate to French",
            "conversation_id": conv_id,
            "skills_required": ["math", "translation"],
        }
        resp = await client.post("/tasks/new_task/", json=task_payload)
        assert resp.status_code == 202, resp.text
        initial_task_id = resp.json()["task_id"]

        # 4. Our agent, authenticated with its API key, cannot answer a task
        #    MAS routed to another agent. Format of the key: "agent_id:api_key".
        result_payload_1 = {
            "task_id": initial_task_id,
            "result": "4",
            "conversation_id": conv_id,
            "agent_id": agent1_id,
            "history": [{"role": "user", "message": "Calculate..."}],
            "future_actions": [[agent2_id, "Translate 4 to French"]],
        }
        agent_headers = {"X-API-Key": f"{agent1_id}:{agent1_key}"}
        resp = await client.post(
            "/tasks/task-result/", json=result_payload_1, headers=agent_headers
        )
        assert resp.status_code == 403, f"{resp.status_code} {resp.text}"

        # 5. The worker agent completes it
        task = await _wait_for_final_status(client, initial_task_id)
        assert task["status"] == "completed", task
        assert task["agent_id"] not in (agent1_id, agent2_id)

        # The conversation history has the user message and the agent's answer
        resp = await client.get(f"/conversations/get_history/{conv_id}")
        assert resp.status_code == 200, resp.text
        assert len(resp.json()) >= 2, resp.json()
    finally:
        for agent_id in (agent1_id, agent2_id):
            await client.delete(f"/agents/unregister/{agent_id}")
        if conv_id:
            await client.delete(f"/conversations/delete-conversation/{conv_id}")


async def test_websocket_connection(authenticated_client):
    """The chat WebSocket accepts the admin's token for its own conversation."""
    client, token = authenticated_client

    resp = await client.post("/conversations/create-conversation/", json={"name": "WS Test"})
    assert resp.status_code == 200, resp.text
    conv_id = str(resp.json()["conversation_id"])

    try:
        ws_uri = f"{WS_BASE_URL}/chat/{conv_id}/?token={token}&agent_id=test_ws_agent"
        async with connect(ws_uri) as websocket:
            # The server keeps the socket open; a ping gets a pong.
            pong = await websocket.ping()
            await asyncio.wait_for(pong, timeout=5)
    finally:
        await client.delete(f"/conversations/delete-conversation/{conv_id}")


async def test_websocket_refuses_a_bad_token(authenticated_client):
    """Without a valid token the chat WebSocket is refused or closed at once, never served."""
    client, _ = authenticated_client

    resp = await client.post("/conversations/create-conversation/", json={"name": "WS Auth Test"})
    assert resp.status_code == 200, resp.text
    conv_id = str(resp.json()["conversation_id"])
    try:
        ws_uri = f"{WS_BASE_URL}/chat/{conv_id}/?token=not-a-token&agent_id=test_ws_agent"
        with pytest.raises(Exception) as refused:
            async with connect(ws_uri) as websocket:
                await asyncio.wait_for(websocket.recv(), timeout=5)
        assert not isinstance(refused.value, TimeoutError), "the socket stayed open"
    finally:
        await client.delete(f"/conversations/delete-conversation/{conv_id}")
