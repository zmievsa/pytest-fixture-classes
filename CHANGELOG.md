# Changelog

## 2.0.1 (2026-12-20)

- Switched the build backend from `uv_build` to Hatchling (`hatchling>=1.27`)
  and restored the test suite, compatibility checks, and packaging metadata in
  the source distribution (fixing [#12](https://github.com/zmievsa/pytest-fixture-classes/issues/12)).
  Thanks to **Blake Sims ([@TRYINGTHINGSYO](https://github.com/TRYINGTHINGSYO))**
  for implementing this in [#13](https://github.com/zmievsa/pytest-fixture-classes/pull/13).

## 2.0.0 (2026-12-12)

- Python 3.11 is now the minimum supported version. The test matrix covers
  Python 3.11 through 3.15. Python 3.7–3.10 users can stay on 1.1.0.
- Installing the package now installs pytest. The optional `asyncio` extra
  installs pytest-asyncio for async generator factories.
- Fixture classes now use their constructor signatures for dependency injection.
  A fixture named `fixture_cls` can now be used as a dependency.

## 1.1.0 (2026-12-12)

- Added `@fixture_call` for synchronous and asynchronous factories that yield a
  value and clean it up when the fixture scope ends. Existing generator methods
  keep their usual behavior. Thanks to **Kai Harder ([@kasium](https://github.com/kasium))**,
  the original author of generator support in [#10](https://github.com/zmievsa/pytest-fixture-classes/pull/10)
  and co-author of this feature.
