from pytest_fixture_classes import fixture_class


@fixture_class(name="fixture2")
class Fixture2:
    fixture1: int

    def __call__(self) -> int:
        return self.fixture1


@fixture_class(name="fixture3")
class Fixture3:
    """My Docstring"""

    fixture2: Fixture2

    def __call__(self) -> int:
        return self.fixture2()


def test_simple_fixture_usage(fixture3: Fixture3, fixture2: Fixture2, fixture1: int) -> None:
    assert fixture3() == fixture1 == 83


def test_docstring_preservation(fixture3: Fixture3) -> None:
    assert fixture3.__doc__ == "My Docstring"


def test_docstring_generation(fixture2: Fixture2) -> None:
    assert fixture2.__doc__ == "Fixture2(fixture1: int)"


@fixture_class(name="default_factory")
class DefaultFactory:
    fixture1: int = 0


def test__factory__field_has_default__injects_dependency(default_factory: DefaultFactory) -> None:
    assert default_factory.fixture1 == 83


@fixture_class(name="fixture_cls")
class Nested:
    fixture1: int


@fixture_class(name="outer")
class Outer:
    fixture_cls: Nested


def test__factory__dependency_named_fixture_cls__injects_fixture(outer: Outer) -> None:
    assert outer.fixture_cls.fixture1 == 83
