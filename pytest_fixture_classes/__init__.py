from importlib.metadata import version

from .fixture_call import fixture_call
from .fixture_class import fixture_class

__version__ = version("pytest-fixture-classes")

__all__ = ["__version__", "fixture_call", "fixture_class"]
