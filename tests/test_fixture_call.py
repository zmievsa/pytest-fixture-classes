import asyncio
import inspect
from collections.abc import AsyncIterator, Iterator
from contextvars import ContextVar
from dataclasses import FrozenInstanceError
from typing import assert_type

import pytest

from pytest_fixture_classes import fixture_call, fixture_class


@pytest.fixture
def events() -> Iterator[list[str]]:
    yield from _event_log()


def _event_log() -> Iterator[list[str]]:
    log: list[str] = []
    yield log
    setups = [entry for entry in log if not entry.startswith("closed ")]
    assert log == setups + ["closed " + name for name in reversed(setups)]


@fixture_class(name="make_resource")
class MakeResource:
    """A resource factory."""

    events: list[str]

    @fixture_call
    def __call__(self, name: str, *, count: int = 1) -> Iterator[str]:
        """Make a resource."""
        if count < 0:
            raise ValueError("invalid count")
        if not count:
            return
        current: ContextVar[str] = ContextVar("current")
        token = current.set(name)
        self.events.append(name)
        yield name * count
        current.reset(token)
        self.events.append("closed " + name)


@fixture_class(name="make_async_resource")
class MakeAsyncResource:
    events: list[str]

    @fixture_call
    async def __call__(self, name: str, *, count: int = 1) -> AsyncIterator[str]:
        if count < 0:
            raise ValueError("invalid count")
        if not count:
            return
        current: ContextVar[str] = ContextVar("current")
        token = current.set(name)
        await asyncio.sleep(0)
        self.events.append(name)
        yield name * count
        await asyncio.sleep(0)
        current.reset(token)
        self.events.append("closed " + name)


@pytest.mark.asyncio
async def test__factory__multiple_calls__defers_cleanup(make_resource: MakeResource, events: list[str]) -> None:
    assert assert_type(make_resource("a", count=2), str) == "aa"
    assert make_resource(name="b") == "b"
    assert events == ["a", "b"]
    assert list(inspect.signature(make_resource).parameters) == ["name", "count"]
    assert make_resource.__call__.__doc__ == "Make a resource."
    assert make_resource.__doc__ == "A resource factory."
    with pytest.raises(FrozenInstanceError):
        make_resource.events = []


@pytest.mark.asyncio
async def test__async_factory__concurrent_calls__defers_cleanup(
    make_async_resource: MakeAsyncResource, events: list[str]
) -> None:
    assert assert_type(await make_async_resource("a", count=2), str) == "aa"
    assert await asyncio.gather(make_async_resource("b"), make_async_resource(name="c")) == ["b", "c"]
    assert sorted(events) == ["a", "b", "c"]


def test__factory__failed_setup__raises_immediately(
    make_resource: MakeResource,
) -> None:
    assert make_resource("a") == "a"
    with pytest.raises(ValueError, match="invalid count"):
        make_resource("b", count=-1)
    with pytest.raises(RuntimeError, match="didn't yield"):
        make_resource("c", count=0)


@pytest.mark.asyncio
async def test__async_factory__failed_setup__raises_immediately(
    make_async_resource: MakeAsyncResource,
) -> None:
    assert await make_async_resource("a") == "a"
    with pytest.raises(ValueError, match="invalid count"):
        await make_async_resource("b", count=-1)
    with pytest.raises(RuntimeError, match="didn't yield"):
        await make_async_resource("c", count=0)


@fixture_class(name="stream")
class Stream:
    def __call__(self) -> Iterator[int]:
        yield 1
        yield 2


@fixture_class(name="async_stream")
class AsyncStream:
    async def __call__(self) -> AsyncIterator[int]:
        yield 1
        yield 2


@pytest.mark.asyncio
async def test__unmarked_generators__multiple_values__remain_iterable(
    stream: Stream,
    async_stream: AsyncStream,
) -> None:
    assert list(stream()) == [1, 2]
    assert [item async for item in async_stream()] == [1, 2]


def test__fixture_call__wrong_method__raises_at_definition() -> None:
    with pytest.raises(TypeError, match="only supported on __call__"):

        @fixture_call
        def helper(self: object) -> Iterator[int]:
            yield 1

    with pytest.raises(TypeError, match="requires a generator"):

        class InvalidFactory:
            @fixture_call
            def __call__(self) -> Iterator[int]:
                return iter([1])


@pytest.mark.asyncio
async def test__async_factory__different_loop__rejects_before_setup(
    make_async_resource: MakeAsyncResource,
    events: list[str],
) -> None:
    async def call() -> str:
        return await make_async_resource("a")

    loop = asyncio.get_running_loop()
    with pytest.raises(RuntimeError, match="same event loop"):
        await loop.run_in_executor(None, lambda: asyncio.run(call()))
    assert not events


@pytest.fixture(scope="module")
def module_events() -> Iterator[list[str]]:
    yield from _event_log()


@fixture_class(name="make_shared", scope="module")
class MakeShared:
    module_events: list[str]

    @fixture_call
    def __call__(self, name: str) -> Iterator[str]:
        self.module_events.append(name)
        yield name
        self.module_events.append("closed " + name)


@pytest.mark.parametrize("name", ["first", "second"])
def test__module_factory__across_tests__keeps_resources_open(
    make_shared: MakeShared,
    name: str,
    module_events: list[str],
) -> None:
    assert make_shared(name) == name
    assert all(not event.startswith("closed ") for event in module_events)


@pytest.fixture
def retained() -> Iterator[list[MakeResource]]:
    factories: list[MakeResource] = []
    yield factories
    with pytest.raises(RuntimeError, match="active fixture"):
        factories[0]("late")


def test__factory__after_teardown__rejects_new_calls(
    retained: list[MakeResource],
    make_resource: MakeResource,
) -> None:
    retained.append(make_resource)


@fixture_class(name="slow_factory")
class SlowFactory:
    @fixture_call
    async def __call__(self, started: asyncio.Event, stopped: asyncio.Event) -> AsyncIterator[int]:
        started.set()
        try:
            await asyncio.Event().wait()
            yield 1
        finally:
            stopped.set()


@pytest.mark.asyncio
async def test__async_factory__cancelled_during_setup__stops_setup(
    slow_factory: SlowFactory,
) -> None:
    started, stopped = asyncio.Event(), asyncio.Event()
    task = asyncio.create_task(slow_factory(started, stopped))
    await asyncio.wait_for(started.wait(), timeout=2)
    task.cancel()
    await asyncio.wait([task], timeout=2)
    assert task.cancelled()
    assert stopped.is_set()


def test__fixture_call__static_method__rejects_missing_instance() -> None:
    with pytest.raises(TypeError, match="requires an instance method"):

        @fixture_class
        class InvalidStatic:
            @staticmethod
            @fixture_call
            def __call__(name: str) -> Iterator[str]:
                yield name


def test__fixture_class__loop_scope_on_sync_method__rejects_configuration() -> None:
    with pytest.raises(TypeError, match="loop_scope requires an async"):

        @fixture_class(loop_scope="module")
        class InvalidLoop:
            def __call__(self) -> int:
                return 1


@pytest.mark.asyncio
async def test__async_call__outside_fixture__rejects_call() -> None:
    class NotAFixture:
        @fixture_call
        async def __call__(self) -> AsyncIterator[int]:
            yield 1

    with pytest.raises(RuntimeError, match="active async fixture"):
        await NotAFixture()()


@fixture_class(name="cancel_factory")
class CancelFactory:
    events: list[str]

    @fixture_call
    async def __call__(self, caller: asyncio.Task[object]) -> AsyncIterator[int]:
        self.events.append("ready")
        caller.cancel()
        yield 1
        self.events.append("closed ready")


@pytest.mark.asyncio
async def test__async_call__cancelled_at_yield__still_cleans_up(
    cancel_factory: CancelFactory, events: list[str]
) -> None:
    async def call() -> int:
        task = asyncio.current_task()
        assert task is not None
        return await cancel_factory(task)

    with pytest.raises(asyncio.CancelledError):
        await asyncio.create_task(call())
    assert events == ["ready"]
