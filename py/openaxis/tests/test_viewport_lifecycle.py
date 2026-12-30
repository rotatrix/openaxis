import asyncio
import json
from pathlib import Path
import unittest

import msgpack

from openaxis.async_navigation_session import AsyncNavigationSession
from openaxis.client import OpenAxisClient
from openaxis.navigation_session import NavigationSession
from openaxis.navigation import UNAVAILABLE
from openaxis.types import CameraPose, ConnectionState, MotionStart, Request


FIXTURE = json.loads((Path(__file__).resolve().parents[3] / "fixtures/openaxis-1.0/viewport-lifecycle.json").read_text())
POSE = CameraPose(t=(0, 0, 3), fov=1)


class Adapter:
    context = None

    def capture_context(self):
        return self.context

    def is_current(self, context):
        return context is self.context

    def begin_query(self, context):
        return self

    def resolve(self, name):
        if name == "camera.pose":
            return POSE.value()
        if name == "viewport.bounds":
            return {"bounds": FIXTURE["bounds"]}
        return UNAVAILABLE


class AsyncAdapter(Adapter):
    async def capture_context(self):
        return super().capture_context()

    async def is_current(self, context):
        return super().is_current(context)

    async def begin_query(self, context):
        return self

    async def resolve(self, name):
        return super().resolve(name)


class Scheduler:
    def post(self, callback):
        asyncio.get_running_loop().call_soon(callback)


class Socket:
    def __init__(self):
        self.messages = []

    async def send(self, raw):
        self.messages.append(msgpack.unpackb(raw, raw=False))


class ViewportLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_reporter_lifecycle(self):
        for asynchronous in (False, True):
            for declared in (False, True):
                with self.subTest(asynchronous=asynchronous, declared=declared):
                    await self.lifecycle(asynchronous, declared)

    async def lifecycle(self, asynchronous, declared):
        client = OpenAxisClient(client_name="viewport-test")
        client._ws = socket = Socket()
        if asynchronous:
            adapter = AsyncAdapter()
            session = AsyncNavigationSession(client, adapter, reports_viewport_bounds=declared)
        else:
            adapter = Adapter()
            session = NavigationSession(client, adapter, Scheduler(), reports_viewport_bounds=declared)

        async def drain():
            for _ in range(8):
                await asyncio.sleep(0)

        async def capture():
            await drain()
            stage = []
            for message in socket.messages:
                if message["type"] != "viewport.bounds":
                    continue
                if message["bounds"] is None:
                    self.assertNotIn("gesture_id", message)
                    stage.append("clear")
                else:
                    self.assertEqual(message["bounds"], FIXTURE["bounds"])
                    if "gesture_id" in message:
                        self.assertEqual(message["gesture_id"], 7)
                        stage.append("bound")
                    else:
                        stage.append("idle")
            socket.messages.clear()
            return stage

        try:
            client._set_state(ConnectionState.CONNECTED)
            stages = [await capture()]
            adapter.context = object()
            session.viewport_changed()
            stages.append(await capture())
            client._dispatch_message(MotionStart(gesture_id=7))
            client._dispatch_message(Request(id=1, method="navigation.query", params={"gesture_id": 7, "values": ["camera.pose"]}))
            await drain()
            session.viewport_changed()
            stages.append(await capture())
            adapter.context = None
            client._dispatch_message(CameraPose(t=(0, 0, 4), fov=1, gesture_id=7, seq=1))
            stages.append(await capture())
            client._set_state(ConnectionState.DISCONNECTED)
            client._set_state(ConnectionState.CONNECTED)
            stages.append(await capture())
            self.assertEqual(stages, FIXTURE["reports"]["declared" if declared else "auto"])
        finally:
            if asynchronous:
                await session.close()
            else:
                session.close()
