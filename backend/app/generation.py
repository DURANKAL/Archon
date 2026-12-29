"""Generation as a server task.

A reply is produced by an asyncio task that is independent of any HTTP connection. It keeps the text
in memory for live subscribers, saves partial text to the database every STREAM_SAVE_INTERVAL_SECONDS,
and writes the final state in one transaction. A phone that drops and reconnects simply attaches again:
it receives the text so far, then the live tokens.

All database writes use short sessions through asyncio.to_thread, so the event loop is never blocked
and no SQLAlchemy session is shared between threads.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator
from contextlib import aclosing

from app import config, store
from app.errors import LLMError
from app.llm import GenerationResult, llm_stream
from app.schemas import ChatMessage

log = logging.getLogger("archon.generation")

PING_SECONDS = 15.0
_active: dict[str, "Generation"] = {}


class Generation:
    def __init__(self, message_id: str, conversation_id: str):
        self.message_id = message_id
        self.conversation_id = conversation_id
        self.parts: list[str] = []
        self.finished = False
        self.status = "streaming"
        self.error: str | None = None
        self.stop_requested = False
        self.task: asyncio.Task | None = None
        self.done = asyncio.Event()
        self._cond = asyncio.Condition()

    @property
    def text(self) -> str:
        return "".join(self.parts)

    async def publish(self, token: str) -> None:
        async with self._cond:
            self.parts.append(token)
            self._cond.notify_all()

    async def finish(self, status: str, error: str | None) -> None:
        async with self._cond:
            self.status, self.error, self.finished = status, error, True
            self._cond.notify_all()
        self.done.set()

    async def subscribe(self) -> AsyncIterator[tuple]:
        """Yield ("snapshot", text), then ("token", t) as they arrive, ("ping",) while idle, and ("end", status, error)."""
        sent = len(self.parts)
        yield ("snapshot", "".join(self.parts[:sent]))
        while True:
            async with self._cond:
                try:
                    await asyncio.wait_for(
                        self._cond.wait_for(lambda: len(self.parts) > sent or self.finished), PING_SECONDS
                    )
                except asyncio.TimeoutError:
                    pass
                new_parts = self.parts[sent:]
                sent = len(self.parts)
                finished = self.finished
            if new_parts:
                for token in new_parts:
                    yield ("token", token)
            elif not finished:
                yield ("ping",)
            if finished:
                yield ("end", self.status, self.error)
                return


def get(message_id: str) -> Generation | None:
    return _active.get(message_id)


def start(message_id: str, conversation_id: str, history: list[ChatMessage], mode: str) -> Generation:
    """Start generating the reply for message_id. Must be called from the running event loop."""
    gen = Generation(message_id, conversation_id)
    _active[message_id] = gen  # the registry also keeps the task alive until it finishes
    gen.task = asyncio.create_task(_run(gen, history, mode), name=f"generate-{message_id}")
    return gen


async def _run(gen: Generation, history: list[ChatMessage], mode: str) -> None:
    result = GenerationResult()
    status, error = "complete", None
    last_save = 0.0  # 0 means the first token is saved straight away, so provider and model are recorded early
    try:
        async with aclosing(llm_stream(history, mode, result)) as tokens:
            async for token in tokens:
                await gen.publish(token)
                now = time.monotonic()
                if now - last_save >= config.STREAM_SAVE_INTERVAL_SECONDS:
                    last_save = now
                    await asyncio.to_thread(
                        store.save_partial, gen.message_id, gen.text, result.provider, result.model
                    )
    except asyncio.CancelledError:
        if gen.stop_requested:
            status = "stopped"
        else:  # the server is shutting down
            status, error = "error", "Interrupted by a restart"
    except LLMError as exc:
        status, error = "error", str(exc)
    except Exception:
        log.exception("generation failed for message %s", gen.message_id)
        status, error = "error", "Something went wrong while generating the reply."

    try:
        await asyncio.to_thread(
            store.finalize_message, gen.message_id, gen.text, status, error,
            result.provider, result.model, result.tokens_in, result.tokens_out,
        )
    except Exception:
        log.exception("could not save the final state of message %s", gen.message_id)
    finally:
        await gen.finish(status, error)
        _active.pop(gen.message_id, None)


async def stop(message_id: str, wait_seconds: float = 10.0) -> bool:
    """Ask a running reply to stop. Returns False if it was not running (already finished)."""
    gen = _active.get(message_id)
    if gen is None or gen.task is None:
        return False
    gen.stop_requested = True
    gen.task.cancel()
    try:
        await asyncio.wait_for(gen.done.wait(), wait_seconds)
    except asyncio.TimeoutError:
        log.warning("reply %s did not stop within %.0fs", message_id, wait_seconds)
    return True


async def stop_conversation(conversation_id: str) -> None:
    """Stop whatever is generating in a conversation (before it is deleted or cleared)."""
    for gen in [g for g in _active.values() if g.conversation_id == conversation_id]:
        await stop(gen.message_id)


async def shutdown() -> None:
    """Server stopping: cancel running replies; each saves its partial text and is marked as interrupted."""
    gens = list(_active.values())
    for gen in gens:
        if gen.task is not None:
            gen.task.cancel()
    if gens:
        await asyncio.gather(*(g.done.wait() for g in gens), return_exceptions=True)
