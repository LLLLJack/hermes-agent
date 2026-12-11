"""The periodic gateway status must reconcile activity between turn boundaries."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

from gateway import run as gateway_run


@pytest.mark.asyncio
async def test_heartbeat_refreshes_work_count_on_gateway_loop(monkeypatch):
    loop = asyncio.get_running_loop()
    gateway_thread = threading.get_ident()
    stop = threading.Event()
    live_counts = iter((2, 0))
    status = {"gateway_state": "running", "active_agents": 1}
    published_counts = []

    def count_active_work():
        assert threading.get_ident() == gateway_thread
        return next(live_counts)

    def publish(**fields):
        status.update(fields)
        published_counts.append(status["active_agents"])
        if len(published_counts) == 2:
            stop.set()

    def heartbeat_only(label, fn):
        if label == "Runtime heartbeat":
            fn()

    monkeypatch.setattr(gateway_run, "_housekeeping_chore", heartbeat_only)
    monkeypatch.setattr(gateway_run, "_write_runtime_status_quiet", publish)
    await asyncio.to_thread(
        gateway_run._start_gateway_housekeeping, stop, loop=loop,
        interval=0, runner=SimpleNamespace(_active_work_count=count_active_work),
    )

    assert published_counts == [2, 0]
    assert status["gateway_state"] == "running"
