import asyncio

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import settings, task_events
from app.services.task_engine import task_engine


def test_task_events_coalesce_and_release_listener():
    app = FastAPI()
    app.websocket("/ws/tasks")(task_events)
    with TestClient(app) as client:
        async def signal():
            for _ in range(100):
                task_engine._changed()
            await asyncio.sleep(0)

        with client.websocket_connect("/ws/tasks", params={"token": settings.WS_AUTH_TOKEN}) as ws:
            assert ws.receive_text() == "changed"
            client.portal.call(signal)
            assert ws.receive_text() == "changed"
        assert not task_engine.listeners
