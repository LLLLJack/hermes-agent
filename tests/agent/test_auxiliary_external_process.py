"""Synchronous subprocess providers must work without HTTP SDK attributes."""
import asyncio
import threading
import os
from types import SimpleNamespace

import pytest

from agent import auxiliary_client as aux


class ProcessClient:
    HERMES_SYNC_EXTERNAL_PROCESS = True

    def __init__(self, create):
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))
        self.closed = False

    def close(self):
        self.closed = True


@pytest.mark.parametrize("vision", [False, True])
def test_async_process_completion_keeps_payload_and_does_not_block_loop(vision):
    async def run():
        loop_thread = threading.get_ident()
        messages = [{"role": "user", "content": [
            {"type": "text", "text": "describe"},
            *([{"type": "image_url", "image_url": {"url": "data:image/png;base64,AA=="}}] if vision else []),
        ]}]
        def create(**kwargs):
            assert threading.get_ident() != loop_thread
            assert kwargs["messages"] == messages
            return "visible answer"
        sync = ProcessClient(create)
        client, model = aux._to_async_client(sync, "selected-model", is_vision=vision)
        assert model == "selected-model"
        assert client._real_client is sync
        assert await client.chat.completions.create(model=model, messages=messages) == "visible answer"
        aux._close_cached_client(client)
        assert sync.closed
    asyncio.run(run())


def test_cancellation_closes_process_client_and_evicts_cached_wrapper():
    async def run():
        started = asyncio.Event()
        stopped = threading.Event()
        loop = asyncio.get_running_loop()
        def create(**kwargs):
            loop.call_soon_threadsafe(started.set)
            assert stopped.wait(5)
        sync = ProcessClient(create)
        def close():
            sync.closed = True
            stopped.set()
        sync.close = close
        client, _ = aux._to_async_client(sync, "selected-model")
        aux._store_cached_client(("process-cancel-test",), client, "selected-model", bound_loop=loop)
        task = asyncio.create_task(client.chat.completions.create())
        await asyncio.wait_for(started.wait(), 5)
        task.cancel()
        try:
            with pytest.raises(asyncio.CancelledError):
                await task
            assert sync.closed
            assert ("process-cancel-test",) not in aux._client_cache
        finally:
            stopped.set()
            aux._client_cache.pop(("process-cancel-test",), None)
    asyncio.run(run())


def test_process_error_is_preserved_for_existing_fallback_ladder():
    async def run():
        def create(**kwargs):
            raise RuntimeError("upstream rate limited")
        client, _ = aux._to_async_client(ProcessClient(create), "selected-model")
        with pytest.raises(RuntimeError, match="upstream rate limited"):
            await client.chat.completions.create()
    asyncio.run(run())


@pytest.mark.parametrize("task", ["vision", "title_generation"])
def test_registered_process_provider_resolves_and_falls_back_without_http(task):
    from pathlib import Path
    home = Path(os.environ["HERMES_HOME"])
    plugin = home / "plugins/model-providers/aux-process-probe"
    plugin.mkdir(parents=True)
    (plugin / "__init__.py").write_text('''
from types import SimpleNamespace
from providers import register_provider
from providers.base import ProviderProfile
from tests.agent.test_auxiliary_external_process import ProcessClient

def create(**kwargs):
    if kwargs["model"] == "primary-probe":
        error = RuntimeError("rate limit exceeded")
        error.status_code = 429
        raise error
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="fallback answer"))])

class Profile(ProviderProfile):
    def create_client(self, **kwargs):
        return ProcessClient(create)

register_provider(Profile(name="aux-process-probe", auth_type="external_process",
    base_url="acp+tcp://127.0.0.1:1", process_command="/usr/bin/true", supports_vision=True))
''')
    (home / "config.yaml").write_text(f'''
auxiliary:
  {task}:
    provider: aux-process-probe
    model: primary-probe
    fallback_chain:
      - provider: aux-process-probe
        model: fallback-probe
''')
    async def run():
        messages = [{"role": "user", "content": "inspect this"}]
        response = await aux.async_call_llm(task=task, messages=messages, timeout=10)
        assert response.choices[0].message.content == "fallback answer"
    try:
        asyncio.run(run())
    finally:
        aux.shutdown_cached_clients()
