# Suggested GitHub repository settings

Maintainers with admin access can apply these settings (agents cannot set topics or labels without API scope).

## Description

Turn JSON slide specs into governed PowerPoint, PDF, and PNG exports with offline CI-friendly rendering.

## Topics (8-12)

- `powerpoint`
- `pptx`
- `presentations`
- `pdf`
- `weasyprint`
- `accessibility`
- `wcag`
- `cli`
- `python`
- `pydantic`
- `document-generation`
- `open-source`

## Labels to create

| Label | Color suggestion | Use |
| --- | --- | --- |
| `good first issue` | `#7057ff` | Small, scoped tasks for new contributors |
| `help wanted` | `#008672` | Maintainer would welcome external PRs |
| `bug` | `#d73a4a` | Incorrect behavior |
| `enhancement` | `#a2eeef` | Features and improvements |
| `documentation` | `#0075ca` | Docs-only changes |
| `ci` | `#1d76db` | Workflows and smoke tests |

Reference these labels in [ROADMAP.md](../ROADMAP.md) and the README contributing section.

## Branch protection (recommended)

- Require status checks: `Python 3.11 (Ubuntu)` and `Python 3.12 (Ubuntu)` from `.github/workflows/ci.yml`
- Require pull request reviews before merge to `main`