# agent-skill-design-audit

A portable agent skill for auditing a single HTML page for the
generic AI-made look and basic design hygiene: WCAG text contrast,
typography, spacing, and slop patterns. It works in Claude Code,
Codex, and Gemini CLI as a skill, and in ChatGPT or Gemini chat as
a pasted playbook.

Most AI-generated pages look the same: a purple-to-blue gradient,
system fonts, grey text nobody can read, and five font sizes doing
the job of two. This skill catches that look with measurements, not
taste.

## Install

```bash
git clone https://github.com/Gamttae/agent-skill-design-audit.git
```

Then copy the directory into your agent's skills folder (same `SKILL.md`
format works in all of them):

| Tool | Skills folder |
| --- | --- |
| Claude Code | `~/.claude/skills/design-audit` |
| Codex | `~/.codex/skills/design-audit` |
| Gemini CLI | `~/.gemini/skills/design-audit` |
| ChatGPT / Gemini chat | paste `SKILL.md` into a Custom GPT's or Gem's instructions, or attach it and say "follow this skill" |

`SKILL.md` at the repo root is the skill; `scripts/` holds its tool.

## Use the script directly

No Claude needed — the script is plain Python 3.9+, zero dependencies.

```bash
python scripts/design_audit.py page.html
python scripts/design_audit.py page.html --css style.css
python scripts/design_audit.py page.html --format json
```

It prints one line per finding (`DA001 [error] line 12: ...`) and a
summary. Exit codes: `0` clean, `2` findings, `1` usage error.

## What it checks

| Rule | What it catches |
| --- | --- |
| DA001 | Text contrast below WCAG 4.5:1 |
| DA002 | Default system font stack only, or no font-family |
| DA003 | Purple-to-blue gradient, the AI default |
| DA004 | More than 3 distinct px font sizes |
| DA005 | An `<img>` with no alt attribute |
| DA006 | No `<h1>`, or more than one |

The CSS matcher is simple (tag, class, and id selectors; last part
of descendant selectors only). Elements whose colors cannot be
resolved (semi-transparent rgba, `currentColor`) are skipped, not
flagged.

## Development

Tests need pytest (`pip install pytest`); `python -m unittest` finds
0 tests because the suite is plain test functions, not unittest.TestCase classes.

```bash
python -m pytest          # 31 tests
```

## License

MIT
