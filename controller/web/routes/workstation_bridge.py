"""Carry the UI's workstation connections over the same port as the controller."""
from __future__ import annotations

import asyncio
from http.client import HTTPConnection, HTTPException as HTTPClientError
import inspect
import json
import logging
from urllib.parse import urlencode

import websockets
from fastapi import APIRouter, Body, HTTPException, Request, Response, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState
from websockets.exceptions import WebSocketException

from models import MachineType
from web import state
from web.routes.machines import robot_control_connection

router = APIRouter()
logger = logging.getLogger(__name__)
# Older websockets versions always connect directly. Newer ones also support OS proxies.
_DIRECT = {"proxy": None} if "proxy" in inspect.signature(websockets.connect).parameters else {}


def _same_origin(connection):
    origin = connection.headers.get("origin")
    scheme = {"ws": "http", "wss": "https"}.get(connection.url.scheme, connection.url.scheme)
    return origin is None or origin == f"{scheme}://{connection.url.netloc}"


def _workstation(machine_id):
    machine = state.machines_config.get(machine_id)
    if machine is None or machine.type != MachineType.WORKSTATION:
        raise HTTPException(404, "Workstation not found")
    return machine


def _ws_url(host, port, path):
    authority = f"[{host}]" if ":" in host else host
    return f"ws://{authority}:{port}{path}"


async def _relay(browser, url, *, max_size):
    code = 1000
    try:
        # Only tell the browser it is connected once the selected service has accepted it.
        async with websockets.connect(url, open_timeout=3, close_timeout=1, max_size=max_size, **_DIRECT) as upstream:
            await browser.accept()

            async def from_browser():
                while True:
                    message = await browser.receive()
                    if message["type"] == "websocket.disconnect":
                        return
                    await upstream.send(message["text"] if message.get("text") is not None else message["bytes"])

            async def from_workstation():
                async for message in upstream:
                    if isinstance(message, str):
                        await browser.send_text(message)
                    else:
                        await browser.send_bytes(message)

            tasks = [asyncio.create_task(from_browser()), asyncio.create_task(from_workstation())]
            try:
                done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    task.result()
            finally:
                # Closing either end releases its paired connection, including control ownership.
                for task in tasks:
                    task.cancel()
                await asyncio.gather(*tasks, return_exceptions=True)
    except WebSocketDisconnect:
        pass
    except (OSError, asyncio.TimeoutError, WebSocketException) as exc:
        logger.debug("Workstation WebSocket unavailable: %s", exc)
        code = 1011
    finally:
        if WebSocketState.DISCONNECTED not in (browser.client_state, browser.application_state):
            await browser.close(code=code)


@router.websocket("/ws/machines/{machine_id}/planner")
async def planner(browser: WebSocket, machine_id: str):
    machine = state.machines_config.get(machine_id)
    if not _same_origin(browser) or machine is None or machine.type != MachineType.WORKSTATION:
        await browser.close(code=1008)
        return
    # The planner sends whole session histories, which may exceed the library's 1 MiB default.
    await _relay(browser, _ws_url(machine.host, state.PLANNER_WS_PORT, "/ws/planner"), max_size=None)


@router.websocket("/ws/machines/{machine_id}/robot-control")
async def robot_control(browser: WebSocket, machine_id: str):
    if not _same_origin(browser):
        await browser.close(code=1008)
        return
    try:
        target = await robot_control_connection(machine_id)
    except HTTPException:
        await browser.close(code=1008)
        return
    query = urlencode({"robot_id": target.robot_id, "ros_domain_id": target.ros_domain_id})
    await _relay(browser, _ws_url(target.host, target.port, f"{target.path}?{query}"), max_size=2**20)


def _send_llm_input(host, body):
    connection = HTTPConnection(host, state.WEB_BRIDGE_HTTP_PORT, timeout=5)
    try:
        connection.request("POST", state.LLM_INPUT_HTTP_PATH, body, {"Content-Type": "application/json"})
        reply = connection.getresponse()
        payload = reply.read(65537)
        if len(payload) > 65536:
            raise HTTPException(502, "Invalid response from workstation web bridge")
        return Response(payload, status_code=reply.status, media_type="application/json")
    finally:
        connection.close()


@router.post("/api/machines/{machine_id}/llm-input")
async def send_llm_input(machine_id: str, request: Request, text: str = Body(embed=True)):
    if not _same_origin(request):
        raise HTTPException(403, "Cross-origin request denied")
    host = _workstation(machine_id).host
    body = json.dumps({"text": text}, ensure_ascii=False).encode("utf-8")
    if len(body) > 65536:
        raise HTTPException(413, "Request body is too large")
    try:
        return await asyncio.to_thread(_send_llm_input, host, body)
    except TimeoutError:
        raise HTTPException(504, "Workstation web bridge timed out")
    except (OSError, HTTPClientError):
        raise HTTPException(502, "Workstation web bridge unavailable")
