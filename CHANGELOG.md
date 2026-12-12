# Changelog

## 1.1.0 (2026-12-12)

- Added `@fixture_call` for synchronous and asynchronous factories that yield a
  value and clean it up when the fixture scope ends. Existing generator methods
  keep their usual behavior. Thanks to **Kai Harder ([@kasium](https://github.com/kasium))**,
  the original author of generator support in [#10](https://github.com/zmievsa/pytest-fixture-classes/pull/10)
  and co-author of this feature.
