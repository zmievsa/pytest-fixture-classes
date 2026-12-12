"""Check the optional plugin boundary in isolated tox environments."""

from collections.abc import AsyncIterator
from importlib.util import find_spec

import pytest

from pytest_fixture_classes import fixture_call, fixture_class


class AsyncFactory:
    @fixture_call
    async def __call__(self) -> AsyncIterator[int]:
        yield 1


def test__async_factory__missing_or_legacy_plugin__explains_requirement() -> None:
    if find_spec("pytest_asyncio") is None:
        with pytest.raises(ImportError, match="requires pytest-asyncio"):
            fixture_class(AsyncFactory)
    else:
        with pytest.raises(TypeError, match="loop_scope requires pytest-asyncio"):
            fixture_class(AsyncFactory, loop_scope="module")
