import inspect
import sys
from contextlib import ExitStack
from dataclasses import dataclass
from functools import partial
from textwrap import dedent
from typing import (
    Any,
    AsyncIterator,
    Callable,
    Dict,
    Iterable,
    Iterator,
    Optional,
    Sequence,
    TypeVar,
    Union,
    overload,
)

import pytest
from typing_extensions import Literal, dataclass_transform

from .fixture_call import _AsyncStack

T = TypeVar("T", bound=type)

_ScopeName = Literal["session", "package", "module", "class", "function"]


def _async_fixture(
    loop_scope: Optional[_ScopeName],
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
        (cls,),
        {
            "__slots__": ("_fixture_stack",),
            "__module__": cls.__module__,
            "__doc__": cls.__doc__,
        },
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
        async with _AsyncStack() as stack:
            object.__setattr__(instance, "_fixture_stack", stack)
            try:
                yield instance
            finally:
                object.__delattr__(instance, "_fixture_stack")

    return create_async if async_call else create


@overload
def fixture_class(
    fixture_cls: T,
    *,
    scope: "Union[_ScopeName, Callable[[str, pytest.Config], _ScopeName]]" = ...,
    loop_scope: Optional[_ScopeName] = None,
    params: Optional[Iterable[object]] = ...,
    autouse: bool = ...,
    ids: Optional[
        Union[Sequence[Optional[object]], Callable[[Any], Optional[object]]]
    ] = ...,
    name: Optional[str] = ...,
) -> T: ...


@overload
def fixture_class(
    fixture_cls: None = ...,
    *,
    scope: "Union[_ScopeName, Callable[[str, pytest.Config], _ScopeName]]" = ...,
    loop_scope: Optional[_ScopeName] = None,
    params: Optional[Iterable[object]] = ...,
    autouse: bool = ...,
    ids: Optional[
        Union[Sequence[Optional[object]], Callable[[Any], Optional[object]]]
    ] = ...,
    name: Optional[str] = None,
) -> Callable[[T], T]: ...


@dataclass_transform(eq_default=False, order_default=False, kw_only_default=False)
def fixture_class(
    fixture_cls: Optional[type] = None,
    *,
    scope: "Union[_ScopeName, Callable[[str, pytest.Config], _ScopeName]]" = "function",
    loop_scope: Optional[_ScopeName] = None,
    params: Optional[Iterable[object]] = None,
    autouse: bool = False,
    ids: Optional[
        Union[Sequence[Optional[object]], Callable[[Any], Optional[object]]]
    ] = None,
    name: Optional[str] = None,
) -> object:
    def inner(fixture_cls: type) -> object:
        fixture_dataclass: type
        if sys.version_info >= (3, 10):
            fixture_dataclass = dataclass(
                frozen=True, repr=False, eq=False, slots=True
            )(fixture_cls)
        else:
            fixture_dataclass = dataclass(frozen=True, repr=False, eq=False)(
                fixture_cls
            )
        register: Callable[..., Callable[..., object]] = pytest.fixture
        call = inspect.getattr_static(fixture_dataclass, "__call__", None)
        if isinstance(call, (classmethod, staticmethod)):
            if getattr(call.__func__, "__fixture_call__", False):
                raise TypeError("@fixture_call requires an instance method")
        managed = getattr(call, "__fixture_call__", None) is True
        async_call = managed and inspect.iscoroutinefunction(call)
        if loop_scope is not None and not async_call:
            raise TypeError("loop_scope requires an async @fixture_call")

        if managed:
            func = _managed_fixture(fixture_dataclass, async_call)
            # Expose only the original dependencies to pytest.
            setattr(func, "__signature__", inspect.signature(fixture_dataclass))
            setattr(func, "__name__", fixture_dataclass.__name__)
            if async_call:
                register = _async_fixture(loop_scope)
        else:
            args = list(
                inspect.signature(getattr(fixture_dataclass, "__init__")).parameters
            )[1:]
            func_def = dedent(
                f"""
                def {fixture_dataclass.__name__}({', '.join(args)}):
                    return fixture_cls({', '.join(args)})
            """
            )
            namespace: Dict[str, Callable[..., object]] = {
                "fixture_cls": fixture_dataclass
            }
            exec(func_def, namespace)
            func = namespace[fixture_dataclass.__name__]

        func.__module__ = fixture_cls.__module__
        func.__doc__ = fixture_cls.__doc__ or fixture_dataclass.__doc__
        return register(
            scope=scope, params=params, autouse=autouse, ids=ids, name=name
        )(func)

    return inner if fixture_cls is None else inner(fixture_cls)
