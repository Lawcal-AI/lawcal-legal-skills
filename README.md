# Lawcal Legal Skills

Open, reusable **AI agent skills, prompts, personalities, and runtime scaffolding**
for legal and legaltech work — with a strong focus on Israeli law. Built by
[Lawcal AI](https://lawcal.ai) and shared for the benefit of the wider legal-AI
community.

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
| `skills/legal-il/` | 13 Israeli-law skills — legal research, privacy/compliance, pensions, gov API, company lookup, and specialized domains |
| `skills/legal/` | Core matter workflows — case mapping, new-matter intake |
| `skills/media/`, `skills/productivity/` | Supporting skills — transcription, OCR & document handling |
| `prompts/` | Ready-to-use legal prompts — contract review, Hebrew legal intake, hearing prep, deadline finding, client updates |
| `personalities/` | Agent personas — legal drafter, researcher, professional, main legal assistant |
| `skill-bundles/` | Bundle definitions that compose skills into higher-level workflows (legal analysis, mapping, summary, risk finder) |
| `agent/` | Runtime scaffolding — example `SOUL` (agent identity), `GUARDRAILS`, and a personalization intake template |
| `registry/` | The manifest **framework** — a JSON Schema + apply engine for declaring which skills a workspace runs (desired-state, per-tenant) |
| `docker/` | The document/media **toolchain** we install — `Dockerfile.toolchain` + `requirements.txt` |

Many skills ship in both English (`SKILL.md`) and Hebrew (`SKILL_HE.md`).

## The document toolchain

Legal work is document work. `docker/` documents the exact libraries we install
so an agent can handle real files — Word, PDF, PowerPoint, Excel, and Outlook
`.msg` emails — plus table extraction and OCR/transcription lanes:

- **System:** `poppler-utils` (PDF text), `pandoc` (any-to-any conversion), `ffmpeg` (audio/video)
- **Python:** `python-docx`, `python-pptx`, `pymupdf` / `pymupdf4llm`, `pdfplumber`, `openpyxl`, `pandas`, `beautifulsoup4` + `lxml`, `extract-msg`, `edge-tts`

```bash
# System deps (Debian/Ubuntu)
sudo apt-get install -y poppler-utils pandoc ffmpeg
# Python deps
pip install -r docker/requirements.txt
# Or build the reference image
docker build -f docker/Dockerfile.toolchain -t legal-agent-toolchain .
```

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

## The registry (declarative workspaces)

`registry/` is the small framework we use to describe a workspace as a
desired-state manifest — which skills are enabled/disabled, pinned to a release.
It's model- and infra-agnostic; see `registry/schema/tenant-manifest.schema.json`
and `registry/tenants/demo-tenant.manifest.json` for a runnable example. This is
the seam that lets a hosted legal OS connect to and manage these skills later.

## Contributing

Issues and PRs welcome — new Israeli-law skills, translations, corrections to
legal references, and improvements to existing skills. Please keep skills
self-contained and cite authoritative sources for any legal thresholds or rules
(these change; never hardcode a remembered number).

## Credits

26 of the skills come from [Skills IL](https://github.com/skills-il), an open-source
collection of Israeli AI agent skills, used under the MIT License. See
[THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md) for the list and the license notices.
`youtube-content` is adapted from [Hermes Agent](https://github.com/NousResearch/hermes-agent)
by Nous Research, also under the MIT License.

## License

[MIT](./LICENSE) © 2026 Lawcal AI. Use freely, including commercially.
Skills from Skills IL and Hermes Agent keep their own copyright notices; see
[THIRD_PARTY_NOTICES.md](./THIRD_PARTY_NOTICES.md).
