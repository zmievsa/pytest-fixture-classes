"""Per-call setup and teardown for fixture classes."""

import asyncio
import inspect
from contextlib import AsyncExitStack, ExitStack, asynccontextmanager, contextmanager
from contextvars import copy_context
from functools import wraps
from typing import (
    AsyncContextManager,
    AsyncIterator,
    Callable,
    Coroutine,
    Iterator,
    TypeVar,
    overload,
)

from typing_extensions import Concatenate, ParamSpec

P = ParamSpec("P")
OwnerT = TypeVar("OwnerT")
ValueT = TypeVar("ValueT")


class _AsyncStack(AsyncExitStack):
    def __init__(self) -> None:
        super().__init__()
        self.loop = asyncio.get_running_loop()

    async def enter(self, manager: AsyncContextManager[ValueT]) -> ValueT:
        if asyncio.get_running_loop() is not self.loop:
            raise RuntimeError(
                "The test and the fixture must use the same event loop. "
                "Set matching loop_scope values on the test and fixture class."
            )

        # Keep both halves of the generator in one task so ContextVar tokens
        # and task-local context managers remain valid through teardown.
        ready: asyncio.Future[ValueT] = self.loop.create_future()
        release = asyncio.Event()

        async def finish() -> None:
            release.set()
            await task

        async def run() -> None:
            async with manager as value:
                self.push_async_callback(finish)
                ready.set_result(value)
                await release.wait()

        task = self.loop.create_task(run())

        try:
            await asyncio.wait((ready, task), return_when=asyncio.FIRST_COMPLETED)
        except BaseException:
            # Once ready, the stack owns cleanup even if the caller is cancelled.
            if not ready.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
            raise
        if task.done():
            await task  # Propagate setup errors to the caller.
        return ready.result()


@overload
def fixture_call(
    fn: Callable[Concatenate[OwnerT, P], Iterator[ValueT]],
) -> Callable[Concatenate[OwnerT, P], ValueT]: ...


@overload
def fixture_call(
    fn: Callable[Concatenate[OwnerT, P], AsyncIterator[ValueT]],
) -> Callable[Concatenate[OwnerT, P], Coroutine[object, object, ValueT]]: ...


def fixture_call(
    fn: Callable[Concatenate[OwnerT, P], object],
) -> Callable[Concatenate[OwnerT, P], object]:
    """Return the yielded value and defer cleanup until fixture teardown."""
    if getattr(fn, "__name__", None) != "__call__":
        raise TypeError("@fixture_call is only supported on __call__")

    if inspect.isasyncgenfunction(fn):
        async_manager = asynccontextmanager(fn)

        @wraps(fn)
        async def async_call(self: OwnerT, *args: P.args, **kwargs: P.kwargs) -> object:
            stack = getattr(self, "_fixture_stack", None)
            if not isinstance(stack, _AsyncStack):
                raise RuntimeError("@fixture_call requires an active async fixture")
            return await stack.enter(async_manager(self, *args, **kwargs))

        setattr(async_call, "__fixture_call__", True)
        return async_call

    if inspect.isgeneratorfunction(fn):
        manager = contextmanager(fn)

        @wraps(fn)
        def call(self: OwnerT, *args: P.args, **kwargs: P.kwargs) -> object:
            stack = getattr(self, "_fixture_stack", None)
            if not isinstance(stack, ExitStack):
                raise RuntimeError("@fixture_call requires an active fixture")
            context = copy_context()
            resource = manager(self, *args, **kwargs)
            value = context.run(resource.__enter__)
            # Resume every generator normally, even if a later cleanup failed.
            stack.callback(context.run, resource.__exit__, None, None, None)
            return value

        setattr(call, "__fixture_call__", True)
        return call

    raise TypeError("@fixture_call requires a generator or async generator method")
