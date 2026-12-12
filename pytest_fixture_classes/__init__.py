import sys

if sys.version_info >= (3, 8):
    import importlib.metadata as importlib_metadata
else:
    import importlib_metadata

from .fixture_call import fixture_call
from .fixture_class import fixture_class

__version__ = importlib_metadata.version("pytest-fixture-classes")

__all__ = ["fixture_class", "fixture_call", "__version__"]
