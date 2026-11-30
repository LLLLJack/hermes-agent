"""Async auxiliary bridge for explicitly declared synchronous process clients."""
import asyncio
import logging
from types import SimpleNamespace
from typing import Any


def async_process_client(sync_client: Any, adapter_type: Any) -> Any:
    """Honor existing async shims before adapting declared synchronous processes."""
    from agent.auxiliary_client import _client_declares
    if _client_declares(sync_client, "HERMES_SKIP_ASYNC_WRAP"):
        return sync_client
    if _client_declares(sync_client, "HERMES_SYNC_EXTERNAL_PROCESS"):
        return AsyncExternalProcessClient(sync_client, adapter_type)
    return None


class AsyncExternalProcessClient:
    """Keep the process transport and its cancellation owner, without HTTP credentials."""

    HERMES_SKIP_ASYNC_WRAP = True

    def __init__(self, sync_client: Any, adapter_type: Any):
        self._real_client = sync_client
        self._adapter = adapter_type(sync_client.chat.completions)
        self.chat = SimpleNamespace(completions=self)
        provider = getattr(sync_client, "_hermes_aux_effective_provider", None)
        if provider:
            self._hermes_aux_effective_provider = provider

    async def create(self, **kwargs):
        try:
            return await self._adapter.create(**kwargs)
        except asyncio.CancelledError:
            # Cancelling to_thread alone leaves the process running. Retire this
            # client (as on other poisoned auxiliary transports) and cancel its work.
            from agent.auxiliary_client import _evict_cached_client_instance
            _evict_cached_client_instance(self._real_client)
            try:
                await asyncio.to_thread(self.close)
            except Exception:
                logging.getLogger(__name__).warning("Could not close cancelled auxiliary process client", exc_info=True)
            raise

    def close(self):
        self._real_client.close()
