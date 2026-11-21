"""
Test Observability Endpoints

This module tests the availability of observability-related endpoints:
- /metrics (Prometheus)
- /rabbitmq/heartbeat (Health check)

Usage:
    python tests/mas/client_tests/test_observability_endpoints.py
"""

import asyncio
import os

import httpx
import pytest

BASE_URL = os.getenv("TEST_BASE_URL", "http://localhost:8000")
USERNAME = os.getenv("TEST_ADMIN_USER", "admin")
PASSWORD = os.getenv("TEST_ADMIN_PASS", "")


pytestmark = pytest.mark.requires_stack


async def login() -> str:
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=10.0) as client:
        r = await client.post(
            "/auth/token",
            data={"username": USERNAME, "password": PASSWORD},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        assert r.status_code == 200, f"Login as {USERNAME} failed: {r.status_code} {r.text}"
        return r.json()["access_token"]


def bearer_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def test_observability():
    print("🚀 Starting Observability Endpoints Test...")

    headers = bearer_headers(await login())

    async with httpx.AsyncClient(base_url=BASE_URL, headers=headers, timeout=10.0) as client:
        # 1. Prometheus metrics: the process metrics and MAS's own.
        print("\n1️⃣  Checking /metrics endpoint...")
        r = await client.get("/metrics")
        assert r.status_code == 200, f"/metrics failed: {r.status_code} {r.text[:300]}"
        for metric in ("python_gc_objects_collected_total", "process_virtual_memory_bytes"):
            assert metric in r.text, f"{metric} missing from /metrics"
        mas_metrics = sorted(
            {
                line.split("{")[0].split(" ")[0]
                for line in r.text.splitlines()
                if line.startswith("mas_")
            }
        )
        print(f"✅ /metrics answers, MAS metrics: {mas_metrics[:10]}")
        assert mas_metrics, "no mas_* metric in /metrics"

        # 2. RabbitMQ heartbeat (the MAS container's health check).
        print("\n2️⃣  Checking /rabbitmq/heartbeat endpoint...")
        r = await client.post("/rabbitmq/heartbeat")
        assert r.status_code == 200, f"/rabbitmq/heartbeat failed: {r.status_code} {r.text}"
        print("✅ /rabbitmq/heartbeat is accessible")


if __name__ == "__main__":
    asyncio.run(test_observability())
