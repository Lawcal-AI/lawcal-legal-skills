# Lawcal Legal Skills

Open, reusable **AI agent skills, prompts, and personalities** for legal and
legaltech work — with a strong focus on Israeli law. Built by [Lawcal AI](https://lawcal.ai)
and shared for the benefit of the wider legal-AI community.

These are the building blocks of the Lawcal legal operating system. Each skill
is a self-contained, model-agnostic instruction set that works with Claude Code,
Cursor, Windsurf, Gemini CLI, and other agent runtimes that support the
[Agent Skills](https://www.anthropic.com/news/skills) format.

> ⚠️ **Not legal advice.** These skills assist legal workflows. All output must
> be reviewed by a qualified legal professional before it is relied upon.

## What's inside

| Folder | Contents |
|---|---|
| `skills/legal-tech/` | 24 practical legaltech skills — Israeli employment, NDA/confidentiality, litigation deadlines, small claims, consumer protection, rental agreements, wills & inheritance, tender proposals, and more |
| `skills/legal-il/` | 13 Israeli-law skills — legal research, privacy/compliance, pensions, and specialized domains |
| `skills/legal/` | Core matter workflows — case mapping, new-matter intake |
| `skills/media/`, `skills/productivity/` | Supporting skills — transcription, OCR & document handling |
| `prompts/` | Ready-to-use legal prompts — contract review, Hebrew legal intake, hearing prep, deadline finding, client updates |
| `personalities/` | Agent personas — legal drafter, researcher, professional, main legal assistant |

Many skills ship in both English (`SKILL.md`) and Hebrew (`SKILL_HE.md`).

## Using a skill

Each skill is a directory with a `SKILL.md` (YAML frontmatter + instructions)
and optional `references/`, `scripts/`, and `templates/`. Point your agent at
the skill directory, or copy it into your agent's skills folder.

```
skills/legal-tech/nda-reviewer/
├── SKILL.md            # English instructions
├── SKILL_HE.md         # Hebrew instructions
├── metadata.json       # tags, display names, supported agents
└── references/         # supporting material
```

## Contributing

Issues and PRs welcome — new Israeli-law skills, translations, corrections to
legal references, and improvements to existing skills. Please keep skills
self-contained and cite authoritative sources for any legal thresholds or rules
(these change; never hardcode a remembered number).

## License

[MIT](./LICENSE) © 2026 Lawcal AI. Use freely, including commercially.
