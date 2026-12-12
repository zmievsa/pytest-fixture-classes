"""Run failing tests in isolated pytest sessions to check teardown reports."""

import inspect

import pytest
import pytest_asyncio

pytest_plugins = ["pytester"]


@pytest.mark.parametrize("asynchronous", [False, True])
@pytest.mark.parametrize(
    "name, message",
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


def test__async_module_factory__shared_loop__closes_at_module_end(
    pytester: pytest.Pytester,
) -> None:
    if "loop_scope" not in inspect.signature(pytest_asyncio.fixture).parameters:
        with pytest.raises(TypeError, match="loop_scope requires pytest-asyncio"):
            from pytest_fixture_classes import fixture_class, fixture_call

            @fixture_class(scope="module", loop_scope="module")
            class Make:
                @fixture_call
                async def __call__(self):
                    yield 1

        return

    pytester.makepyfile(
        """
        import pytest
        from pytest_fixture_classes import fixture_class, fixture_call

        @pytest.fixture(scope="module")
        def closed():
            log = []
            yield log
            assert log == ["b", "a"]

        @fixture_class(name="make", scope="module", loop_scope="module")
        class Make:
            closed: list

            @fixture_call
            async def __call__(self, name):
                yield name
                self.closed.append(name)

        @pytest.mark.asyncio(loop_scope="module")
        @pytest.mark.parametrize("name", ["a", "b"])
        async def test_open(make, name, closed):
            assert await make(name) == name
            assert not closed
    """
    )
    result = pytester.runpytest_subprocess("--asyncio-mode=strict")
    result.assert_outcomes(passed=2)
