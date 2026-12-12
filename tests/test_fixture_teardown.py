"""Run failing tests in isolated pytest sessions to check teardown reports."""

from collections.abc import AsyncIterator, Iterator

import pytest

from pytest_fixture_classes import fixture_call, fixture_class

pytest_plugins = ["pytester"]


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    ("name", "message"),
    [("extra", "generator didn't stop"), ("bad", "ValueError: broken cleanup")],
)
def test__teardown__test_and_cleanup_fail__still_closes_earlier_calls(
    pytester: pytest.Pytester,
    asynchronous: bool,
    name: str,
    message: str,
) -> None:
    prefix = "async " if asynchronous else ""
    wait = "await " if asynchronous else ""
    marker = "@pytest.mark.asyncio" if asynchronous else ""
    pytester.makepyfile(
        f"""
        import pytest
        from pytest_fixture_classes import fixture_class, fixture_call

        @pytest.fixture
        def closed():
            log = []
            yield log
            print("cleanup order", *log)

        @fixture_class(name="make")
        class Make:
            closed: list

            @fixture_call
            {prefix}def __call__(self, name):
                yield name
                self.closed.append(name)
                if name == "extra":
                    yield name
                if name == "bad":
                    raise ValueError("broken cleanup")

        {marker}
        {prefix}def test_failure(make):
            {wait}make("first")
            {wait}make("{name}")
            {wait}make("last")
            assert False
    """
    )
    result = pytester.runpytest_subprocess("-s", "--asyncio-mode=strict")
    result.assert_outcomes(failed=1, errors=1)
    result.stdout.fnmatch_lines([f"*cleanup order last {name} first*"])
    assert message in result.stdout.str()


@pytest.fixture(scope="module")
def opened() -> list[str]:
    return []


@pytest.fixture(scope="module")
def closed(opened: list[str]) -> Iterator[list[str]]:
    log: list[str] = []
    yield log
    assert log == list(reversed(opened))


@fixture_class(name="make", scope="module", loop_scope="module")
class Make:
    closed: list[str]
    opened: list[str]

    @fixture_call
    async def __call__(self, name: str) -> AsyncIterator[str]:
        self.opened.append(name)
        yield name
        self.closed.append(name)


@pytest.mark.asyncio(loop_scope="module")
@pytest.mark.parametrize("name", ["a", "b"])
async def test__async_module_factory__shared_loop__closes_at_module_end(
    make: Make, name: str, closed: list[str]
) -> None:
    assert await make(name) == name
    assert not closed
