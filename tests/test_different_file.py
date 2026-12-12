from .test_fixture_class import Fixture3

pytest_plugins = ["tests.test_fixture_class"]


def test_another_file(fixture1: int, fixture3: Fixture3) -> None:
    """Discover fixture classes defined in another module."""
    assert fixture1 == fixture3() == 83
