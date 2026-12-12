"""Run each README example against the installed distribution."""

import re
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]


def test__readme__python_examples__work_in_a_new_project(pytester: pytest.Pytester) -> None:
    readme = Path(__file__).parents[1] / "README.md"
    examples = re.findall(r"^```python\n(.*?)^```", readme.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL)
    assert examples
    pytester.makepyfile(**{f"test_example_{index}": code for index, code in enumerate(examples)})
    pytester.runpytest_subprocess("-q").assert_outcomes(passed=len(examples))
