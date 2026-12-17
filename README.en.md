# Kingdee K3Cloud ERP Skill

[English](README.en.md) | [中文](README.md)

[![CI](https://github.com/adamzhang1987/kingdee-k3cloud-skill/actions/workflows/ci.yml/badge.svg)](https://github.com/adamzhang1987/kingdee-k3cloud-skill/actions/workflows/ci.yml)
[![License](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Release](https://img.shields.io/github/v/release/adamzhang1987/kingdee-k3cloud-skill)](https://github.com/adamzhang1987/kingdee-k3cloud-skill/releases/latest)

A Skill for Kingdee K3Cloud ERP, for any Skill-capable AI agent (**Hermes Agent** first, plus Claude Code, Openclaw, etc.). Injects the "which form, which field, how to query efficiently" know-how directly into the agent, cutting down on field-guessing 500 errors and trial-and-error round trips.

**Core value:**
- **Fewer failed calls**: ships with verified field names and field-level traps (`references/shared/field-reference.md`), avoiding K3Cloud 500 errors from guessed field names
- **Object dictionary (three-level drill-down)**: `objects/index.md` maps a Chinese form name to its `form_id` **and sort key**; `objects/<domain>.md` shows the entity structure; `objects/fields/<form_id>.md` lists **every field of that form, line items included**. K3Cloud mixes `FDate` and `FDATE` in the same account, and guessing wrong is a 500
- **A sort key per form**: paging and export must pass `order_string`, otherwise `OFFSET` paging duplicates and skips rows while row counts still reconcile. The primary key is derived per form (物料 is `FMATERIALID ASC`, not `FID ASC`) — copy it
- **Encodes your own customizations**: every K3Cloud deployment has different custom fields (`F_` prefix) and business processes — `references/shared/object-model.md` teaches the agent to discover your actual field structure via `query_metadata` and turn it into reusable knowledge, instead of hardcoding one company's fields
- **Ready-made workflows**: optimal query paths for daily reports, customer lookups, sales/inventory analysis, order tracking, and more are already built in

> **Using a plain MCP client (Claude Desktop, Cursor, Cline, Cherry Studio, etc. without Skill support)?** Configuring [kingdee-k3cloud-mcp](https://github.com/adamzhang1987/kingdee-k3cloud-mcp) directly gives you all 15 tools — this Skill is an optional enhancement, not a prerequisite. Without it, the agent just has to feel its way through field names by trial and error.

## Prerequisites

This Skill requires a Kingdee K3Cloud MCP Server. The recommended server is [kingdee-k3cloud-mcp](https://github.com/adamzhang1987/kingdee-k3cloud-mcp).

**Overall architecture:**
```
Skill-capable agent (with this Skill installed)
       │ Knowledge injection (form IDs, field names, workflows)
       ↓
Agent + MCP tools (query_bill_json, view_bill, etc.)
       │ Kingdee Web API
       ↓
Kingdee K3Cloud
```

> The MCP Server is compatible with all MCP-enabled clients (Claude Desktop, Cursor, Cline, etc.). This Skill is for any Skill-capable AI agent (**Hermes Agent** is the primary adaptation target) and provides extra domain knowledge injection.

- **Skill (this project)** = Knowledge base + workflow decision trees — the agent automatically uses the correct API patterns, avoiding field name errors
- **MCP Server** = Execution engine with 15 real API tools, compatible with all MCP clients

Both can be used independently, but work best together in a Skill-capable agent.

## Installation

### Option 1: Hermes Agent (Recommended)

Keep the clone **outside** the Hermes source tree and load it with
`skills.external_dirs` — upstream `git pull` then takes effect automatically, and your
private deployment notes never leak into this public repo.

Edit `~/.hermes/config.yaml`:

```yaml
skills:
  external_dirs:
    - /path/to/kingdee-k3cloud-skill
```

After restarting Hermes the skill shows up in the skill index, `skills_list`,
`skill_view`, and as the `/kingdee-k3cloud` slash command.

> Precedence: `project > local (~/.hermes/skills) > skills.create_dir > external_dirs`.
> A same-named skill under `~/.hermes/skills/` **shadows** this one — remove the local
> copy first.

Deployment-specific facts (company name, customers, verified form IDs, export
directory) belong in `references/shared/account-facts.md`. That file is gitignored and
never shipped in the `.skill` bundle; when it is absent the skill runs normally.

### Option 2: Manual install into the profile skills directory

1. Go to the [Releases page](https://github.com/adamzhang1987/kingdee-k3cloud-skill/releases/latest) and download `kingdee-k3cloud.skill`
2. Unpack it into your agent's skills directory (Hermes uses `~/.hermes/skills/`)
3. Restart the agent to activate the skill

### Option 3: Build from Source

```bash
git clone https://github.com/adamzhang1987/kingdee-k3cloud-skill.git
cd kingdee-k3cloud-skill
make build     # produces kingdee-k3cloud.skill
```

Then install the artifact into your agent's skills directory, or point Hermes'
`skills.external_dirs` at the cloned directory.

## Quick Start

1. Set up the MCP Server first, following [kingdee-k3cloud-mcp](https://github.com/adamzhang1987/kingdee-k3cloud-mcp#quick-start) (5 environment variables)
2. Install this Skill into your agent's skills directory as described above, then restart the agent
3. Just ask in natural language — the agent consults the `SKILL.md` decision tree to pick the right form ID and field names automatically, e.g.:
   - "Generate today's business report"
   - "Show me recent orders from customer XX"
   - "Which materials are below the safety stock threshold this month?"

No extra configuration needed — the Skill triggers automatically based on the request.

## Directory Structure

References are split into four layers by **responsibility** — one file answers one
class of question:

```
kingdee-k3cloud/
├── SKILL.md                       # Entry: routing table + hard rules + costliest traps
├── scripts/
│   └── read_mcp_result.py         # Unpack spilled result files
└── references/
    ├── rules/                     # Business rules — the single source of truth
    │   ├── sales-business-rules.md    # Default status / field choice / net sales / categories
    │   └── org-structure.md           # Company short name → K3Cloud org name / ownership
    ├── shared/                    # Methods and contracts shared by every task
    │   ├── object-model.md            # Metadata layers / where form_id comes from / key casing
    │   ├── field-reference.md         # Field availability, forbidden keys, naming traps
    │   ├── clarification-rules.md     # Ask before guessing
    │   ├── delivery-rules.md          # Result blocks / file delivery
    │   ├── large-query-strategy.md    # Span → tool → integrity checks
    │   ├── mcp-result-contract.md     # Response shapes / money-verification gate
    │   ├── filter-string-forms.md     # The two filter_string forms
    │   ├── common-errors.md           # Error text → cause → next step
    │   └── account-facts.md           # This account's verified facts (private, not shipped)
    ├── workflows/                 # One file per task
    │   ├── daily-report-workflow.md
    │   ├── sales-analysis-workflow.md
    │   ├── periodic-report-workflow.md
    │   ├── inventory-analysis-workflow.md
    │   ├── order-tracking-workflow.md
    │   ├── export-and-pivot-workflow.md
    │   ├── reconciliation-workflow.md
    │   ├── customer-query-guide.md
    │   ├── gl-voucher-guide.md
    │   ├── write-operations.md
    │   ├── report-example.md
    │   ├── material-attribute-join.md
    │   └── material-code-segments.md
    └── objects/                   # This account's object dictionary (private, generated)
        ├── README.md                  # Usage / coverage / regeneration
        ├── index.md                   # All 1750 objects: name → form_id / table / date-status keys
        ├── verified_form_ids.json     # Live-verified form_ids (the ones a table name can't give)
        ├── production-mgmt.md …       # One file per business domain (17, incl. 4 supply-chain)
        └── fields/
            └── <form_id>.md           # Per form: every field, grouped by entity (755 files)
```

`objects/` is generated by `scripts/build_object_dictionary.py` from the ERP metadata
export. It contains this account's real table names, so it is **never committed and
never packaged**; when absent the agent falls back to `query_metadata`.

Splitting field files **by entity** is the core of the design: `## 1. 单据头` holds
organization/customer/date, `## 2. 单据体` holds material/quantity/price/amount/tax —
**the line items**. Which level a key belongs to is then a matter of reading the section
heading, not memorising `_H` / `_D` suffix conventions (real deployments have plenty of
counter-examples).

Each entity section also prints its **primary key**, which serves three purposes:
`count_bill`'s `key_field`, the `order_string` sort key, and paging dedup in code.

## Covered Scenarios

- **ERP data queries**: sales orders, purchase orders, inventory, materials, customers, suppliers, AR/AP, receipts/payments, expense claims, production orders, fixed assets
- **Daily business report generation**: standard 5-step query process, optimal token path
- **Customer information management**: customer queries, birthday filtering, category/representative mapping
- **Bill operations**: create, submit, audit, unaudit, push-down
- **Error troubleshooting**: field name validation, `form_id` lookup, date/status key casing, 500 handling, data volume control
- **Object discovery**: given only a Chinese form name, look up its `form_id` candidate and table

## Design Philosophy

Uses **Progressive Disclosure** layered design:

| Level | Content | Load timing |
|-------|---------|-------------|
| Level 1 | Skill name + description | Always in context |
| Level 2 | SKILL.md (routing + hard rules + costliest traps) | Loaded when skill is triggered |
| Level 3 | `references/rules` / `shared` / `workflows` / `objects` | Loaded on demand, one file at a time |

The four layers follow one rule: **one file, one class of question.** Whether a field is
*usable* lives in `shared/field-reference.md`; whether it is *the right one to use* lives
in `rules/`; what it is *called on this form in this account* lives in `objects/`. No
criterion is written twice, and `make refs` verifies every citation resolves to a real
file.

## Contributors

<a href="https://github.com/adamzhang1987/kingdee-k3cloud-skill/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=adamzhang1987/kingdee-k3cloud-skill" alt="Contributors" />
</a>

Made with [contrib.rocks](https://contrib.rocks).

## License

[Apache-2.0](LICENSE) © Adam Zhang

> The bundle published to ClawHub is distributed under MIT-0 (per ClawHub's registry policy); the source repository remains Apache-2.0.
