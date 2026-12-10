# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 0.1.x | Yes |

## Reporting a vulnerability

Please report security issues privately rather than opening a public GitHub issue.

1. Use [GitHub Security Advisories](https://github.com/jian-hong/deckforge/security/advisories/new) for this repository if you have access, **or**
2. Open a minimal issue titled `Security report` and ask maintainers to enable private contact (do not include exploit details in public text).

Include steps to reproduce, affected versions, and impact. We aim to acknowledge reports within 5 business days.

## Scope

- Dependencies: keep `pip install -e ".[dev]"` environments updated; CI runs on pinned ranges in `pyproject.toml`.
- Secrets: never commit API keys. Core render and governance paths are offline; optional future LLM assist must stay off by default with mock mode for CI.

## Safe defaults

- Example JSON uses fictional company names and metrics only.
- Strict governance mode is the default for `deckforge render`.