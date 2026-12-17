# tests/ (owner: tester; tests/golden owned by ml-engineer)
Strategy, suite IDs and the FR/NFR/guardrail coverage matrix: [STRATEGY.md](STRATEGY.md) (T-10).

- `vectors/`: hp1 cross-implementation test vectors (`hp1.json`), their independent generator, and the Python cross-check
- `js/`: node:test suites (hash.js vs the vectors)
- `privacy/`: `sentinel_scan.py` leak-scan helper (+ unit tests) and the privacy-leak suites
- `golden/`: golden images / expected output hashes per ENGINE_VERSION (ml-engineer)
- `unit/`, `integration/`, `print/`, `determinism/`, `e2e/`: planned in STRATEGY.md §2

Every test references an FR/NFR/guardrail ID.

```sh
python3.12 tests/vectors/generate_hp1.py --check
python3.12 -m unittest discover -s tests/vectors -p 'test_*.py' -v
python3.12 -m unittest discover -s tests/privacy -p 'test_*.py' -v
node --test 'tests/js/**/*.test.mjs'
```
