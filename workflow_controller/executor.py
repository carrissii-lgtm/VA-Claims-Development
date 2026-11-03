"""Executors. This build has only MockExecutor, which returns fixed fictional responses; it never contacts a model or
the network. A production executor is out of scope. Every call is made inside no_network(), which makes any socket
connection fail, so an accidental network call is an error rather than a silent request.
"""

import contextlib
import socket
import time
from datetime import datetime, timezone

from .contracts import read_json


class SimulatedCrash(Exception):
    """Stands in for the process dying mid-attempt (after the claim, before the result is recorded)."""


class NetworkBlocked(RuntimeError):
    pass


@contextlib.contextmanager
def no_network():
    def refuse(*args, **kwargs):
        raise NetworkBlocked("Network access is disabled in the workflow controller.")

    saved = (socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo)
    socket.socket.connect = refuse
    socket.socket.connect_ex = refuse
    socket.create_connection = refuse
    socket.getaddrinfo = refuse
    try:
        yield
    finally:
        socket.socket.connect, socket.socket.connect_ex, socket.create_connection, socket.getaddrinfo = saved


class MockExecutor:
    """Responses keyed by step and attempt number: {"step_id": {"1": {"text": ..., "completion_reason": ...}}}.
    A response with "crash": true simulates the process dying during the attempt."""

    name = "mock-executor/0.1 (fictional responses; no model)"

    def __init__(self, responses_path):
        self.responses = read_json(responses_path)
        self.calls = []

    def execute(self, request: dict) -> dict:
        self.calls.append((request["step_id"], request["attempt"]))
        started = datetime.now(timezone.utc).isoformat(timespec="microseconds")
        t0 = time.perf_counter()
        spec = (self.responses.get(request["step_id"]) or {}).get(str(request["attempt"]))
        if spec is None:
            return {"text": "", "completion_reason": "no_mock_response", "started_at": started,
                    "finished_at": started, "seconds": 0.0}
        if spec.get("crash"):
            raise SimulatedCrash(f"Simulated crash during {request['step_id']} attempt {request['attempt']}.")
        return {"text": spec["text"], "completion_reason": spec.get("completion_reason", "stop"),
                "started_at": started, "finished_at": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
                "seconds": round(time.perf_counter() - t0, 6)}
