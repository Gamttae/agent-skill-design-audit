---
name: design-audit
description: Audit an HTML page for contrast, typography, spacing and the generic AI look. Checks WCAG text contrast, default-only font stacks, the purple-to-blue AI gradient, too many font sizes, images without alt text, and the h1 count. Works in Claude Code, Codex, and Gemini CLI as a skill, and in ChatGPT or Gemini chat as a pasted playbook. Use before shipping a landing page, when a page looks AI-made, or after generating a UI.
---

# Design audit

Most AI-generated pages look the same: a purple-to-blue gradient,
system fonts, grey text nobody can read, and five font sizes doing
the job of two. This skill catches that look with measurements, not
taste -- contrast ratios, font counts, and named patterns -- so the
fix is concrete.

## When to use it

- Before shipping a landing page or a generated UI.
- When a page looks AI-made and you cannot say why.
- After generating a UI, before showing it to anyone.
- When a page is hard to read and nobody knows which text is the problem.

## How it works

### 1. Open the page

Look at it once, at arm's length, before running anything. Write
down in one line what the page is for and what the one action is.
If you cannot, the audit will not fix it -- the page has no point
yet.

### 2. Run the audit

```bash
python scripts/design_audit.py page.html
python scripts/design_audit.py page.html --css style.css
```

The auditor checks six rules:

| Rule | What it catches | Severity |
| --- | --- | --- |
| DA001 | Text color on its background below WCAG 4.5:1 contrast | error |
| DA002 | Default system font stack only, or no font-family at all | warn |
| DA003 | Purple-to-blue linear gradient, the AI default | warn |
| DA004 | More than 3 distinct px font sizes | warn |
| DA005 | An `<img>` with no alt attribute | warn |
| DA006 | No `<h1>`, or more than one | warn |

Exit codes: `0` clean, `2` findings, `1` usage error.
`--format json` prints the findings as JSON.

### 3. Fix contrast first, then typography, then slop

The order matters. Contrast is readability: a page nobody can read
has no design to judge. Then typography: one font family for body,
one for display at most, three sizes at most. Then the slop
patterns: the default gradient, the missing alt text, the missing
heading. A page that passes all six still needs a human eye -- but
a page that fails them is not ready to ship.

### 4. Answer the five design questions

The auditor catches what is measurable. These questions catch what
is not. Answer each in one line before shipping:

1. **Who is this for?** One person, not "everyone".
2. **What is the one action?** The thing the page exists to make happen.
3. **What would you remove?** If nothing, you have not looked.
4. **Does it look like everything else?** If yes, name the one thing
   that makes it different.
5. **Can you read it at arm's length?** If not, the contrast and
   sizes are wrong, whatever the auditor says.

### 5. Re-run until clean

```bash
python scripts/design_audit.py page.html
```

Ship only when the auditor is clean and the five questions have
answers.

## Rules

- Contrast is not optional. Below 4.5:1 is a failure, not a style.
- One font family for body, one for display at most. A third is a
  mistake until proven otherwise.
- A gradient is a choice, not a default. If you cannot say why it
  is purple and blue, remove it.
- Every image needs alt text. An empty alt (`alt=""`) is a choice
  for decorative images; a missing alt is an oversight.
- One `<h1>` per page. It is the page's name.
- The auditor's CSS matcher is simple: tag, class, and id selectors,
  last part of descendant selectors only. Elements whose colors
  cannot be resolved (semi-transparent rgba, `currentColor`) are
  skipped, not flagged. When in doubt, open the page and look.

## Scripts

- `scripts/design_audit.py` -- stdlib-only page auditor
  (`html.parser`, no dependencies), rules DA001-DA006,
  `--css style.css`, `--format json`, exit `0`/`2`/`1`.

Runs on Python 3.9+ with no dependencies. Tests live in `tests/`
and use pytest.

## Using this skill outside Claude Code

The skill is plain Markdown plus one standalone script, so it works
anywhere:

- **Claude Code:** copy this directory to `~/.claude/skills/design-audit/`
- **Codex:** copy it to `~/.codex/skills/design-audit/`
- **Gemini CLI:** copy it to `~/.gemini/skills/design-audit/`
- **ChatGPT / Gemini chat:** paste this file into a Custom GPT's or a
  Gem's instructions (or attach it and say "follow this skill"), then
  run the script in a terminal.
