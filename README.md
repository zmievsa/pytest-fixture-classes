# Pytest Fixture Classes

Typed [factory fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html#factories-as-fixtures) that work well with dependency injection, autocompletion, type checkers, and language servers.

No mypy plugins required!

## Installation

The current development version requires Python 3.11 or newer. Python 3.7–3.10
users can keep using [1.1.0](https://pypi.org/project/pytest-fixture-classes/1.1.0/).

```sh
uv add --dev pytest-fixture-classes
```

For async generator factories, install `pytest-asyncio` as well. The development
version includes an `asyncio` extra for this dependency.

## Usage

### Quickstart

Here's a factory fixture from [pytest's documentation](https://docs.pytest.org/en/stable/how-to/fixtures.html#factories-as-fixtures):

```python
from collections.abc import Callable

import pytest


@pytest.fixture()
def orders() -> list[str]:
    return ["order1", "order2"]


@pytest.fixture
def make_customer_record(orders: list[str]) -> Callable[[str], dict[str, str | list[str]]]:
    def _make_customer_record(name: str) -> dict[str, str | list[str]]:
        return {"name": name, "orders": orders}

    return _make_customer_record


def test_customer_records(make_customer_record: Callable[[str], dict[str, str | list[str]]]):
    customer_1 = make_customer_record("Lisa")
    customer_2 = make_customer_record("Mike")
    customer_3 = make_customer_record("Meredith")
    assert customer_1["orders"] == customer_2["orders"] == customer_3["orders"] == ["order1", "order2"]
```

And here's the same factory implemented using fixture classes:

```python

import pytest

from pytest_fixture_classes import fixture_class


@pytest.fixture()
def orders() -> list[str]:
    return ["order1", "order2"]


@fixture_class(name="make_customer_record")
class MakeCustomerRecord:
    orders: list[str]

    def __call__(self, name: str) -> dict[str, str | list[str]]:
        return {"name": name, "orders": self.orders}


def test_customer_records(make_customer_record: MakeCustomerRecord):
    customer_1 = make_customer_record("Lisa")
    customer_2 = make_customer_record("Mike")
    customer_3 = make_customer_record("Meredith")
    assert customer_1["orders"] == customer_2["orders"] == customer_3["orders"] == ["order1", "order2"]
```

You can, of course, add any methods you like into the class but I prefer to keep it a simple callable.

### Rationale

The function version repeats the factory signature in every test. With a
fixture class, annotate the parameter once with the class name. Editors can
navigate to `__call__`, suggest its arguments and show the return type.
Type checkers can flag outdated calls when the signature changes.

### Dependencies and call arguments

Declare shared pytest fixtures as fields. Put the arguments that vary from
call to call on `__call__`. Here each test gets a fresh list and can create
several users without repeating the dependency or the factory signature.

```python
import pytest

from pytest_fixture_classes import fixture_class


@pytest.fixture
def users() -> list[str]:
    return []


@fixture_class(name="create_user")
class CreateUser:
    users: list[str]

    def __call__(self, name: str, *, admin: bool = False) -> dict[str, str | bool]:
        self.users.append(name)
        return {"name": name, "admin": admin}


def test_users(create_user: CreateUser, users: list[str]) -> None:
    assert create_user("Lisa", admin=True)["admin"] is True
    assert create_user("Mike")["admin"] is False
    assert users == ["Lisa", "Mike"]
```

### Async Support

Define `__call__` with `async def` and await the factory in your test. Use
`pytest-asyncio` or another async pytest plugin to run the test.

### Cleaning up resources created by a factory

Use `@fixture_call` on a generator `__call__` when each call creates a resource
that needs cleanup. Yield exactly one value, then put the cleanup after `yield`.

```python
from collections.abc import Iterator
from sqlite3 import Connection, connect

from pytest_fixture_classes import fixture_call, fixture_class


@fixture_class(name="make_connection")
class MakeConnection:
    @fixture_call
    def __call__(self, database: str = ":memory:") -> Iterator[Connection]:
        connection = connect(database)
        yield connection
        connection.close()


def test_database(make_connection: MakeConnection) -> None:
    first = make_connection()
    second = make_connection()
    assert first.execute("SELECT 1").fetchone() == (1,)
    assert first is not second
```

The type checker infers `Connection` for both calls. Both connections stay open
until the fixture scope ends, even if the test fails. The second connection
closes first. Each successful setup gets its own cleanup. If one cleanup raises,
the remaining cleanups still run.

Only decorated instance methods get this behavior. Leave off `@fixture_call` to
return a generator that the caller can iterate over. For a resource shared by
the entire factory, declare a regular pytest yield fixture as a field instead.

#### Async cleanup

Install `pytest-asyncio` for async generator factories. Both strict and auto
modes work. Use `AsyncIterator[T]` and await the call. This example uses HTTPX.

```python
from collections.abc import AsyncIterator

import pytest
from httpx import AsyncClient

from pytest_fixture_classes import fixture_call, fixture_class


@fixture_class(name="make_client")
class MakeClient:
    @fixture_call
    async def __call__(self, url: str) -> AsyncIterator[AsyncClient]:
        async with AsyncClient(base_url=url) as client:
            yield client


@pytest.mark.asyncio
async def test_client(make_client: MakeClient) -> None:
    client = await make_client("https://example.org")
    assert not client.is_closed
```

Concurrent calls clean up in reverse order of reaching `yield`. Each call runs
setup and cleanup in its own copy of the caller's context, so changes to
context variables stay local to that call.

The factory and the test must run on the same event loop. For a module-scoped
factory, use `@fixture_class(name="make_client", scope="module", loop_scope="module")`
and mark its tests with `@pytest.mark.asyncio(loop_scope="module")`.
Explicit `loop_scope` requires pytest-asyncio 0.24 or newer. Calling the factory
on a different loop raises an error before setup starts.

## Implementation details

* The fixture_class decorator turns your class into a frozen dataclass with slots so you won't be able to add new attributes to it after definition. You can, however, define any methods you like except `__init__`.

## Development

Install [uv](https://docs.astral.sh/uv/) and GNU Make, then run `make install`.
This installs managed Python 3.11 through 3.15 and the locked development tools.
Use `make hooks` to install the optional prek Git hooks.

| Command | Purpose |
| --- | --- |
| `make test` | Run pytest on the development interpreter. |
| `make test ARGS="-n 2 --asyncio-mode=auto"` | Run tests in parallel with pytest-asyncio in auto mode. |
| `make format` | Apply Ruff fixes and formatting. |
| `make lint` | Run the prek checks and ty. |
| `make check` | Run tox across the supported interpreters, check compatibility and coverage, lint and build. |
| `make check-latest` | Test updated dependencies in a temporary copy, leaving the lockfile unchanged. |
| `make build` | Create the source archive and wheel in `dist/`. |

GitHub Actions runs CI for pushes and pull requests targeting `main`. Linux
runs the full Python matrix, compatibility checks, coverage, lint and build.
Windows and macOS run the tests and type checks on Python 3.11. Dependency
upgrade checks run only when you invoke `make check-latest`.

To check a single interpreter, run `uv run --locked tox run -e py3.11`.
The full matrix combines branch coverage across all environments, including
the minimum pytest version without pytest-asyncio and an older pytest-asyncio
release without `loop_scope` support.

### Releases

Update the project version with `uv version`, update the changelog and commit
the new version and lockfile. Run `make check` before creating a GitHub release
with the exact package version as its tag. The release workflow verifies the
tag, builds the distributions and publishes them to PyPI using trusted publishing.
