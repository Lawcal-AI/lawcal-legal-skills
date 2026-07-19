# Lawcal AI Registry (T1 — proof of concept)

Versioned **content** registry for Lawcal OS tenants. Kills the "source commit ≠ live
fix" pain: change skills / prompts / provider catalog by publishing a registry
**release** and bumping a tenant's pinned ref — **no Docker image rebuild**.

Design finalized 2026-07-16. Full rationale + comparison to `hermesonehq/hermes-registry`:
`lawcal-os-platform/docs/upstream-divergence-and-simplification.md` (§T1).

## Model = catalog (theirs) + control plane (ours)

```
lawcal-registry/
  catalog/
    skills/<category>/<name>/SKILL.md   # native Hermes skills, self-contained
    prompts/  personalities/  skill-bundles/  cron-templates/
    soul/SOUL.base.lawcal.md            # protected base prompt (T2)
    providers/lawcal.json               # typed provider/model catalog
  index.json                           # CI-GENERATED, never hand-edited
  tenants/<slug>.manifest.yaml          # per-tenant DESIRED STATE, pinned to a release
  schema/tenant-manifest.schema.json    # validation
  apply_registry.py                     # the reader (runs in entrypoint)
```

- **Image keeps only** `apply_registry.py` + a baked baseline snapshot (emergency fallback).
- **Registry keeps** all content, as **immutable releases** (git tag / commit).
- **Tenant manifest** declares desired state per item: `present | enabled | disabled | absent`,
  each pinned to an exact version + digest. `enabled/disabled` map to Hermes-native
  `skills.disabled` — no custom runtime.

## What we deliberately took / rejected from hermesonehq/hermes-registry

STEAL: source-folders + CI-generated deterministic catalog; separate typed provider/model
catalog; native `HERMES_HOME` install destinations.
AVOID: mutable-`main` per-file fetch (→ we use immutable releases + verified digests +
atomic swap); marketplace `add` as control plane (→ we use a desired-state tenant manifest
+ lockfile + rollback + audit).

## Apply flow (apply_registry.py)

```
resolve release ref  →  load tenant manifest  →  compute desired state
  →  DRY-RUN diff (present/enabled/disabled/absent per item)
  →  [--apply] stage → verify digest → atomic swap into HERMES_HOME
  →  write skills.disabled into config.yaml (native)
  →  write .lawcal-registry.lock (effective state + prev ref, for rollback/audit)
```

## Status: PROOF OF CONCEPT
Scaffold + runnable reader with a self-check. NOT wired into the live image yet.
Run the self-check:  `python3 apply_registry.py --selfcheck`
