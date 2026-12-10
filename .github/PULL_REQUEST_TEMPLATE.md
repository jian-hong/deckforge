## Summary

<!-- What does this PR change and why? Link GitHub issues with "Fixes #123" when applicable. -->

## Checklist

- [ ] `ruff check .` and `ruff format --check .` pass
- [ ] `pyright src/deckforge` passes
- [ ] `pytest` passes (coverage >= 80%)
- [ ] `bash scripts/smoke_quickstart.sh` passes when CLI behavior changed
- [ ] Tests added or updated for behavior changes
- [ ] README numbers updated only via `benchmarks/` scripts and committed result files
- [ ] No real customer data, credentials, or non-fictional metrics in examples