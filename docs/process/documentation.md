---
summary: "Documentation conventions: folders, front matter, one owner per rule, what goes in CLAUDE.md vs docs/."
---

# Documentation

**Up:** [process](README.md)

## Where a doc goes

| Folder | For |
| --- | --- |
| `docs/architecture/` | how the system fits together; rules both services follow |
| `docs/modules/core/` | one doc per backend area |
| `docs/modules/web/` | one doc per page group |
| `docs/methods/` | the statistics |
| `docs/design/` | the design system |
| `docs/process/` | how work is done and operated; decisions |

Every folder has a `README.md` index with a row per file. Add the row when you add a file.

## Each doc

- YAML front matter with `summary:` (one line).
- An **Up:** line linking its index, and **Related:** links where useful.
- One rule has one owner; other docs link to it.
- Dates absolute; times SGT.

`services/web/tests/test_docs.py` checks the summaries, the indexes and every link between files.

## What goes where

- `README.md` (root): what it is and a quick start.
- `CLAUDE.md` (root): repo map, commands, rules that are easy to break. Keep it short.
- `services/*/CLAUDE.md`: rules for working inside that service.
- The site's *Methods and limits* page is for readers. When a method changes, update it together with `docs/methods/`.

Docs change in the same commit as the behaviour they describe.
