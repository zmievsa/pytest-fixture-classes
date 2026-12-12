import inspect
from collections.abc import AsyncIterator, Callable, Iterable, Iterator, Sequence
from contextlib import ExitStack
from dataclasses import dataclass
from functools import partial, update_wrapper
from typing import Literal, TypeVar, dataclass_transform, overload

import pytest

from .fixture_call import _AsyncStack

ClassT = TypeVar("ClassT", bound=type)

_ScopeName = Literal["session", "package", "module", "class", "function"]


def _async_fixture(
    loop_scope: _ScopeName | None,
) -> Callable[..., Callable[..., object]]:
    try:
        import pytest_asyncio
    except ImportError as exc:
        raise ImportError("Async @fixture_call requires pytest-asyncio") from exc

    if loop_scope is None:
        return pytest_asyncio.fixture
    if "loop_scope" not in inspect.signature(pytest_asyncio.fixture).parameters:
        raise TypeError("loop_scope requires pytest-asyncio >= 0.24")
    return partial(pytest_asyncio.fixture, loop_scope=loop_scope)


def _managed_fixture(cls: type, async_call: bool) -> Callable[..., object]:
    # Give the frozen factory a private slot without adding a dataclass field
    # or changing the constructor pytest uses for dependency injection.
    factory = type(
        cls.__name__,
        (cls,),  # ty: ignore[unsupported-dynamic-base] - the user's class is only known at decoration time
        {"__slots__": ("_fixture_stack",), "__module__": cls.__module__, "__doc__": cls.__doc__},
    )

    def create(**dependencies: object) -> Iterator[object]:
        instance = factory(**dependencies)
        with ExitStack() as stack:
            object.__setattr__(instance, "_fixture_stack", stack)
            try:
                yield instance
            finally:
                object.__delattr__(instance, "_fixture_stack")

    async def create_async(**dependencies: object) -> AsyncIterator[object]:
        instance = factory(**dependencies)
        stack = _AsyncStack()
        object.__setattr__(instance, "_fixture_stack", stack)
        try:
            yield instance
        finally:
            object.__delattr__(instance, "_fixture_stack")
            await stack.aclose()

    return create_async if async_call else create


@overload
def fixture_class(
    fixture_cls: ClassT,
    *,
    scope: _ScopeName | Callable[[str, pytest.Config], _ScopeName] = ...,
    loop_scope: _ScopeName | None = None,
    params: Iterable[object] | None = ...,
    autouse: bool = ...,
    ids: Sequence[object | None] | Callable[..., object] | None = ...,
    name: str | None = ...,
) -> ClassT: ...


@overload
def fixture_class(
    fixture_cls: None = ...,
    *,
    scope: _ScopeName | Callable[[str, pytest.Config], _ScopeName] = ...,
    loop_scope: _ScopeName | None = None,
    params: Iterable[object] | None = ...,
    autouse: bool = ...,
    ids: Sequence[object | None] | Callable[..., object] | None = ...,
    name: str | None = None,
) -> Callable[[ClassT], ClassT]: ...


@dataclass_transform(eq_default=False, order_default=False, kw_only_default=False)
def fixture_class(
    fixture_cls: type | None = None,
    *,
    scope: _ScopeName | Callable[[str, pytest.Config], _ScopeName] = "function",
    loop_scope: _ScopeName | None = None,
    params: Iterable[object] | None = None,
    autouse: bool = False,
    ids: Sequence[object | None] | Callable[..., object] | None = None,
    name: str | None = None,
) -> object:
    def inner(fixture_cls: type) -> object:
        fixture_dataclass: type = dataclass(frozen=True, repr=False, eq=False, slots=True)(fixture_cls)
        register: Callable[..., Callable[..., object]] = pytest.fixture
        call = inspect.getattr_static(fixture_dataclass, "__call__", None)
        if isinstance(call, (classmethod, staticmethod)) and getattr(call.__func__, "__fixture_call__", False):
            raise TypeError("@fixture_call requires an instance method")
        managed = getattr(call, "__fixture_call__", None) is True
        async_call = managed and inspect.iscoroutinefunction(call)
        if loop_scope is not None and not async_call:
            raise TypeError("loop_scope requires an async @fixture_call")

        if managed:
            func = _managed_fixture(fixture_dataclass, async_call)
            if async_call:
                register = _async_fixture(loop_scope)
        else:

            def create(**dependencies: object) -> object:
                return fixture_dataclass(**dependencies)

            func = create

        # pytest discovers fixture dependencies by inspecting the function signature.
        update_wrapper(func, fixture_dataclass, assigned=("__module__", "__name__", "__qualname__"), updated=())
        signature = inspect.signature(fixture_dataclass)
        if not managed:
            # A default on an existing factory field still requests a pytest dependency.
            signature = signature.replace(
                parameters=[param.replace(default=inspect.Parameter.empty) for param in signature.parameters.values()]
            )
        vars(func)["__signature__"] = signature
        func.__doc__ = fixture_cls.__doc__ or fixture_dataclass.__doc__
        return register(scope=scope, params=params, autouse=autouse, ids=ids, name=name)(func)

    return inner if fixture_cls is None else inner(fixture_cls)
