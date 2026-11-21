"""
Test Task Workflow

This module tests the complete task workflow with new Task and TaskResult models:
- Task creation with parent_task_id for hierarchical structure
- TaskResult storage with history and future_actions
- Subtask creation and chaining
- Complete conversation flow with multiple agents

Usage:
    python test_task_workflow.py
"""

import asyncio
import json
import os

import httpx
import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosedOK

BASE_URL = os.getenv("TEST_BASE_URL", "http://localhost:8000")
WS_BASE_URL = os.getenv("TEST_WS_BASE_URL", "ws://localhost:8000")

pytestmark = pytest.mark.requires_stack
LOGIN_PATH = "/auth/token"
USERNAME = os.getenv("TEST_ADMIN_USER", "admin")
PASSWORD = os.getenv("TEST_ADMIN_PASS", "")


def bearer_headers(token: str) -> dict:
    """Generate Bearer token headers for authenticated requests."""
    return {"Authorization": f"Bearer {token}"}


async def login_and_get_token() -> str:
    """
    Authenticate user and retrieve JWT token.

    Returns:
        str: JWT access token

    Raises:
        RuntimeError: If token cannot be extracted from response
    """
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        response = await client.post(
            LOGIN_PATH,
            data={"username": USERNAME, "password": PASSWORD},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        response.raise_for_status()
        data = response.json()
        token = data.get("access_token")
        if not token:
            raise RuntimeError(f"Failed to extract token from response: {data}")
        return token


async def setup_agents_and_conversation(headers_http: dict) -> tuple[dict, str]:
    """
    Register test agents and create a conversation.

    Creates two test agents:
    - agent_test: Handles mathematical operations
    - agent_test2: Handles translation tasks

    Args:
        headers_http (dict): HTTP headers with Bearer token

    Returns:
        tuple: (agent_ids dict, conversation_id str)
    """
    agent_ids = {}
    agent_keys = {}
    async with httpx.AsyncClient(
        base_url=BASE_URL, headers=headers_http, timeout=150.0
    ) as client:
        # Register first agent - math operations
        response = await client.post(
            "/agents/register",
            json={
                "name": "agent_test",
                "skills": ["math", "calculation"],
                "description": "Agent specialized in mathematical operations",
            },
        )

        if response.status_code == 409:
            print("ℹ️  Agent agent_test already exists, cleaning up...")
            # Get existing agent ID
            r = await client.get("/agents/details/")
            r.raise_for_status()
            agents = r.json()
            existing_id = next(
                (a["id"] for a in agents if a["name"] == "agent_test"), None
            )
            if existing_id:
                await client.delete(f"/agents/unregister/{existing_id}")
                # Retry registration
                response = await client.post(
                    "/agents/register",
                    json={
                        "name": "agent_test",
                        "skills": ["math", "calculation"],
                        "description": "Agent specialized in mathematical operations",
                    },
                )

        response.raise_for_status()
        data = response.json()
        agent_ids["agent_test"] = data["agent_id"]
        agent_keys["agent_test"] = data["api_key"]
        print(f"✅ Registered agent_test: {agent_ids['agent_test']}")

        # Register second agent - translation
        response = await client.post(
            "/agents/register",
            json={
                "name": "agent_test2",
                "skills": ["translation", "nlp"],
                "description": "Agent specialized in text translation",
            },
        )

        if response.status_code == 409:
            print("ℹ️  Agent agent_test2 already exists, cleaning up...")
            # Get existing agent ID
            r = await client.get("/agents/details/")
            r.raise_for_status()
            agents = r.json()
            existing_id = next(
                (a["id"] for a in agents if a["name"] == "agent_test2"), None
            )
            if existing_id:
                await client.delete(f"/agents/unregister/{existing_id}")
                # Retry registration
                response = await client.post(
                    "/agents/register",
                    json={
                        "name": "agent_test2",
                        "skills": ["translation", "nlp"],
                        "description": "Agent specialized in text translation",
                    },
                )

        response.raise_for_status()
        data = response.json()
        agent_ids["agent_test2"] = data["agent_id"]
        agent_keys["agent_test2"] = data["api_key"]
        print(f"✅ Registered agent_test2: {agent_ids['agent_test2']}")

        # Create conversation
        response = await client.post(
            "/conversations/create-conversation/",
            json={"name": "Task workflow test conversation"},
        )
        response.raise_for_status()
        conv_id = str(response.json()["conversation_id"])
        print(f"✅ Created conversation: {conv_id}")

        # List conversations to verify
        response = await client.get("/conversations/get-conversations/")
        response.raise_for_status()
        print(
            f"✅ Conversations list retrieved: {len(response.json())} conversation(s)"
        )

    return agent_ids, agent_keys, conv_id


async def create_initial_task(headers_http: dict, conv_id: str, agent_ids: dict) -> str:
    """
    Create initial task that will trigger task creation in DB.

    The system will split this into future_actions:
    1. agent_test: Calculate square root
    2. agent_test2: Translate result

    Args:
        headers_http (dict): HTTP headers with Bearer token
        conv_id (str): Conversation ID
        agent_ids (dict): Agent IDs mapping

    Returns:
        str: Created task ID
    """
    async with httpx.AsyncClient(
        base_url=BASE_URL, headers=headers_http, timeout=150.0
    ) as client:
        response = await client.post(
            "/tasks/new_task/",
            json={
                "demand": "Calculate the square root of 4 and translate the result into English",
                "conversation_id": conv_id,
                "skills_required": ["math", "translation"],
            },
        )
        response.raise_for_status()
        result = response.json()
        task_id = result.get("task_id")
        print(f"✅ Task created: {task_id}")
        print(f"   Message: {result.get('message')}")
        return task_id


async def submit_task_result(
    headers_http: dict,
    task_id: str,
    result: str,
    agent_id: str,
    conv_id: str,
    history: list = None,
    future_actions: list = None,
) -> dict:
    """
    Submit task result from agent (simulating agent work completion).

    Args:
        headers_http (dict): HTTP headers with Bearer token
        task_id (str): Task ID being completed
        result (str): The result/output from the agent
        agent_id (str): Agent ID that completed the task
        conv_id (str): Conversation ID
        history (list, optional): Conversation history
        future_actions (list, optional): Remaining actions to execute

    Returns:
        httpx.Response: The server's answer, for the caller to check.
    """
    if history is None:
        history = []
    if future_actions is None:
        future_actions = []

    payload = {
        "task_id": task_id,
        "result": result,
        "conversation_id": conv_id,
        "agent_id": agent_id,
        "history": history,
        "future_actions": future_actions,
    }

    async with httpx.AsyncClient(
        base_url=BASE_URL, headers=headers_http, timeout=10.0
    ) as client:
        return await client.post("/tasks/task-result/", json=payload)


async def websocket_listener(token: str, conv_id: str, agent_id: str, timeout: int = 5) -> list:
    """
    Listen to WebSocket for real-time message updates.

    Args:
        token (str): JWT authentication token
        conv_id (str): Conversation ID to listen to
        agent_id (str): Agent ID (for routing context)
        timeout (int): Seconds without a message after which listening stops

    Returns:
        list: The messages received. A connection error is raised, not hidden.
    """
    ws_uri = f"{WS_BASE_URL}/chat/{conv_id}/?token={token}&agent_id={agent_id}"
    print(f"🔌 Connecting to WebSocket: {WS_BASE_URL}/chat/{conv_id}/")

    messages = []
    async with connect(ws_uri) as websocket:
        print("✅ WebSocket connected")
        try:
            while True:
                raw = await asyncio.wait_for(websocket.recv(), timeout=timeout)
                try:
                    msg = json.loads(raw)
                except json.JSONDecodeError:
                    msg = raw
                print(f"📨 WebSocket message: {str(msg)[:200]}")
                messages.append(msg)
        except TimeoutError:
            print(f"⏱️  WebSocket timeout ({timeout}s) - no more messages")
        except ConnectionClosedOK:
            print("ℹ️  WebSocket closed by the server")
    return messages


async def check_unassigned_agents_are_refused(
    headers_http: dict,
    agent_ids: dict,
    agent_keys: dict,
    conv_id: str,
    task_id: str,
):
    """
    The registered test agents try to answer a task MAS routed to another agent.

    MAS routes a new task to a worker agent of the stack, and only that agent may
    submit its result: a result from any other agent, even with a valid API key,
    is refused with 403 and changes nothing.
    """
    print("\n" + "=" * 60)
    print("RESULTS FROM AGENTS THE TASK IS NOT ASSIGNED TO")
    print("=" * 60)

    history = [
        {
            "role": "user",
            "message": "Calculate the square root of 4 and translate the result into English",
        }
    ]
    for name, result in (
        ("agent_test", "The square root of 4 is 2."),
        ("agent_test2", "La racine carrée de 4 est 2."),
    ):
        headers_agent = {
            "X-API-Key": f"{agent_ids[name]}:{agent_keys[name]}",
            "Authorization": headers_http["Authorization"],
        }
        response = await submit_task_result(
            headers_http=headers_agent,
            task_id=task_id,
            result=result,
            agent_id=agent_ids[name],
            conv_id=conv_id,
            history=history,
        )
        print(f"ℹ️  {name}: {response.status_code} {response.text[:120]}")
        assert response.status_code == 403, (
            f"{name} completed a task assigned to another agent: "
            f"{response.status_code} {response.text}"
        )


async def wait_for_final_status(headers_http: dict, task_id: str, timeout: float = 180.0) -> dict:
    """Poll GET /tasks/{id} until the task is completed, failed or cancelled."""
    deadline = asyncio.get_running_loop().time() + timeout
    async with httpx.AsyncClient(base_url=BASE_URL, headers=headers_http, timeout=10.0) as client:
        while True:
            response = await client.get(f"/tasks/{task_id}")
            assert response.status_code == 200, response.text
            task = response.json()
            if task["status"] in ("completed", "failed", "cancelled"):
                return task
            assert asyncio.get_running_loop().time() < deadline, (
                f"Task {task_id} still {task['status']} after {timeout:.0f}s"
            )
            await asyncio.sleep(1.0)


async def test_task_workflow():
    """A task is routed to a worker agent and answered; other agents cannot answer it."""
    print("\n" + "=" * 60)
    print("TASK WORKFLOW TEST")
    print("=" * 60)

    # Step 1: Authentication
    token = await login_and_get_token()
    headers = bearer_headers(token)
    print("✅ Authentication successful.")

    # Step 2: Setup
    agent_ids, agent_keys, conv_id = await setup_agents_and_conversation(headers)
    print(f"✅ Setup complete with agents: {list(agent_ids.keys())}")
    try:
        # Step 3: WebSocket listener (background), then the task
        ws_task = asyncio.create_task(
            websocket_listener(token, conv_id, agent_ids["agent_test"], timeout=10)
        )
        await asyncio.sleep(0.5)
        initial_task_id = await create_initial_task(headers, conv_id, agent_ids)
        assert initial_task_id

        # Step 4: agents the task is not assigned to cannot complete it
        await check_unassigned_agents_are_refused(
            headers, agent_ids, agent_keys, conv_id, initial_task_id
        )

        # Step 5: the worker agent answers it
        task = await wait_for_final_status(headers, initial_task_id)
        print(f"✅ Task {initial_task_id}: {task['status']}")
        assert task["status"] == "completed", task
        assert task["agent_id"] not in agent_ids.values()

        # Step 6: the WebSocket carried the task's progress and its result
        messages = await ws_task
        events = [m for m in messages if isinstance(m, dict) and m.get("task_id") == initial_task_id]
        print(f"ℹ️  {len(events)} WebSocket event(s) for the task: {[m.get('type') for m in events]}")
        assert any(m.get("type") == "task_status" for m in events), messages
        assert any(
            m.get("type") == "task_complete" and m.get("content") for m in messages
        ), messages

        # Step 7: the conversation keeps the question and the answer
        async with httpx.AsyncClient(base_url=BASE_URL, headers=headers, timeout=10.0) as client:
            r = await client.get(f"/conversations/get_history/{conv_id}")
            assert r.status_code == 200, r.text
            assert len(r.json()) >= 2, r.json()
    finally:
        async with httpx.AsyncClient(base_url=BASE_URL, headers=headers, timeout=10.0) as client:
            for agent_id in agent_ids.values():
                await client.delete(f"/agents/unregister/{agent_id}")
            await client.delete(f"/conversations/delete-conversation/{conv_id}")

    print("\n" + "=" * 60)
    print("✅ TEST COMPLETED SUCCESSFULLY")
    print("=" * 60)


async def main():
    """Run the workflow as a script."""
    await test_task_workflow()


if __name__ == "__main__":
    asyncio.run(main())
