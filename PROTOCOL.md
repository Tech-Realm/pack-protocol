# Pack Protocol 1.0

Deterministic sharing for agentic codebases: the same environment, the same rules and the same access, every time,
whichever agent opens it.

Status: 1.0, stable (1.0.1: section 6 rules tightened, see 11). 1.1 (draft, additive): repo packs, section 12. Licence: Apache-2.0 (spec, schemas, conformance suite, reference reader).
The key words MUST, SHOULD and MAY are used as in RFC 2119.

Pack Protocol is an open format for **packs**: small, tested recipes that let any AI agent finish one job and prove it.
A pack bundles a spec, optional code, ways to run it, and outcome checks that say what "done" means. Packs live in **spaces**.
A **registry** lists, shares and counts packs over HTTP. Any lab, agent, client or registry can implement it. The reference
implementation is LogicPacks (`lp`, api.logicpacks.io).

Machine-readable parts: `schemas/*.schema.json` (JSON Schema 2020-12) and `openapi.json` (registry API, OpenAPI 3.1).
Conformance: `conformance/run.py` (section 10).

## 1. Files and encoding

Files are UTF-8. `.yaml` files MUST use the YAML subset that the reference reader parses: block mappings and lists, flow
`[a, b]` and `{k: v}`, plain/quoted scalars, `#` comments. No anchors, tags or multi-documents. JSON is valid in their place.
No file in a pack may exceed 1 MB; large media is linked from `refs/`.

## 2. Space

```
space.yaml      REQUIRED  schemas/space.schema.json
README.md       REQUIRED  for people
AGENTS.md       REQUIRED  how an agent uses this space
<pack>/         any folder (any depth) containing pack.yaml
```

`visibility` is `private`, `team` or `public-approved`. In a file, `public-approved` is a request: a registry MUST NOT list a
space publicly until it has reviewed it (registries report `public-pending` meanwhile). `env` declares the key NAMES packs
may use. Never values.

## 3. Pack

```
pack.yaml                 REQUIRED  schemas/pack.schema.json
spec/SPEC.md              REQUIRED  headings: Goal, Steps, Edge cases, Don'ts (any level, case-insensitive)
spec/source.md            REQUIRED  redacted origin notes (no secrets, no personal data)
outcome/checks.yaml       REQUIRED  schemas/checks.schema.json
code/                     OPTIONAL
refs/                     OPTIONAL  links + rights notes
workflow.yaml             OPTIONAL  makes the pack a workflow (section 5)
CHANGELOG.md              OPTIONAL
outcome/results.json      written by clients (section 6), schemas/run-evidence.schema.json
outcome/reviews/*.yaml    written by clients (section 6), schemas/review.schema.json
```

Rules: `name` MUST equal the folder name. Every `needs.env` name MUST be declared in the space's `env`. Each `version` is
`MAJOR.MINOR[.PATCH][-suffix]` and a published version's files MUST NOT change (publish a new version instead).

### 3.1 Evidence fields

`outcome`, `outcome_id`, `inputs`, `tools`, `compute`, `domain_knowledge`, `evidence`, `compatibility` describe what the pack
proves and needs. They are OPTIONAL. Validators SHOULD warn when they are missing and MUST NOT fail a pack for that, except
a malformed `outcome_id`. `outcome_id` is a slug shared by every variant of the same outcome (431 store-specific
ordering packs share one `outcome_id`). `verification`, `reliability` and `cost` are computed (section 6). Values written
in pack.yaml are ignored.

### 3.2 Routes

`routes` lists ways to run the pack in order of preference. Each has `id`, `needs` (`tools`, `env`, `machine`/`machines`),
optional `run` (a shell command run in the pack folder) and `cost` (`free | subscription | local | paid`). A client MUST pick
the first route whose needs are met, unless the user forces one, and SHOULD record the route used. Free routes SHOULD come first.
Route `env` names MUST also be in `needs.env`.

## 4. Checks

`outcome/checks.yaml` lists commands run in the pack folder. A check passes when the exit code equals `expect_exit`
(default 0), stdout contains `expect_stdout` if given, and matches `expect_regex` (multiline) if given, within `timeout`
seconds (default 120). Checks receive `LP_PACK_DIR`, `LP_PACK`, `LP_ROUTE` and inputs as `LP_IN_<NAME>`. `rubric` lines are
for a person or agent to judge and are never executed.

## 5. Workflows

`workflow.yaml` (schemas/workflow.schema.json) chains packs. `use` MUST pin `<space>/<pack>@<version>`. `with` values may
reference `${{ inputs.NAME }}` and `${{ steps.<id>.outputs.NAME }}` of EARLIER steps' declared `outputs` only. A runner runs
steps in order. For each step it runs `run` (if any), then that pack's checks, and every declared output MUST be written as
`NAME=value` lines to the file named by `$LP_OUTPUTS` before the next step starts. The run stops at the first failure.

## 6. Evidence and verification levels

A client that runs checks MUST record the result per version in `outcome/results.json`: `ok`, `passed`, `total`, `route`,
`secs`, and a `history` of runs, each with an environment fingerprint `env` (a hash of OS, CPU, runtime, machine) and an
inputs fingerprint `inputs` (a hash of the `LP_IN_*` values, `default` when none).

| level | name | rule (for the current version) |
|---|---|---|
| L0 | catalogued | no recorded run |
| L1 | executed | checks ran, but the latest runs did not pass every check 3 times in a row |
| L2 | test-verified | the last 3 runs (or more) in a row passed every check |
| L3 | human-verified | L2 + at least one valid human `approve` review of this exact evidence by someone who did not write the pack, notes >= 30 characters |
| L4 | reproducible | L3 + passing runs over >= 3 distinct `inputs` and >= 2 distinct `env` |

**Who wrote it.** `pack.yaml` MAY carry `authored_by`: `agent:<name>` when an AI agent wrote the pack, or `human:@handle`.
The no-self-review rule applies to the human author: `authored_by` if it names a human, else `author`, else the space
`owner`. An agent-written pack can be approved by its owner. Registries SHOULD report how many L3 outcomes were approved
only by their owner.

**Evidence hash.** `evidence_hash` = `sha256:` + hex SHA-256 over, for each file of the pack in sorted path order except
`outcome/results.json`, `outcome/reviews/*`, dotfiles and `INDEX.md`: the UTF-8 relative path, a NUL byte, and the SHA-256
digest of the file (for `pack.yaml`: of its canonical JSON without `verification`, `reliability`, `cost`, `evidence_hash`).
Re-running checks does not change it; changing the pack does.

**Reviews.** A review is valid when its Ed25519 `sig` verifies with `pubkey` over the canonical JSON (sorted keys,
separators `,` `:`) of `pack, space, version, reviewer, date, verdict, notes, evidence, run`, plus `kind, mode,
evidence_hash` when any of those is present. `kind` is `human` (default) or `agent`; only `human` reviews count for L3.
`mode` is `single` or `grid` (many packs judged from one evidence view). A review with an `evidence_hash` counts only while
it equals the pack's current evidence hash. Registries MUST also check that `pubkey` is registered to `reviewer`, and SHOULD
refuse reviews of a version or evidence that is not published (409). `reliability` = passing runs / runs in history.
`cost` = measured compute seconds (and API spend when known).

## 7. Secrets

Key VALUES MUST NOT appear in any pack or space file, registry request, ticket, log or review. Packs name keys
(`UPPER_SNAKE`). Clients give programs placeholders and substitute real values only on the wire to allowed hosts. The reference
client uses `lp_sealed_<20 hex>`. Clients MUST refuse to publish, and registries MUST refuse (HTTP 422) any body or query
containing a secret-looking value. At minimum that covers provider API keys (`sk-…`, `ghp_…`, `AKIA…`, `xox?-…`, `sk_live_…`)
and PEM private keys. A line marked `lp-scan: allow` is exempt in files.

## 8. Registry API

See `openapi.json`. Summary:

- **Identity.** `POST /v1/users {handle, pubkey}` signed with that key. Handles: `^[a-z][a-z0-9_]{2,29}$`, reserved words blocked.
- **Signed requests.** Headers `X-LP-User`, `X-LP-Time` (unix seconds, ±300 s), and `X-LP-Sig` = base64url Ed25519 signature
  over `METHOD\npath?query\nts\nsha256hex(body)`.
- **Discover.** `GET /v1/spaces?q=&category=`, `GET /v1/packs?q=&category=&space=`, `GET /v1/categories`,
  `GET /v1/users/{h}/profile`. Unsigned callers see only `public-approved` spaces. Search matches all words.
- **Fetch.** `GET /v1/spaces/{id}`, `GET /v1/spaces/{id}/packs/{pack}/bundle[?version=]` (`_space` = space files). Answer 404
  for anything the caller can't see; never 403, so existence isn't leaked.
- **Publish.** `POST /v1/spaces` (metadata only), `PUT …/bundle` (files, secret-scanned).
- **Share.** `POST /v1/invites {to, kind: space|pack|key, target, role, ttl}`. Nothing is shared until
  `POST /v1/invites/{id}/accept`. `reject` (recipient) and `cancel` (sender) end it. `POST /v1/unshare` removes access at once.
  Key invites grant use through the owner's agent, never the value.
- **Review.** `POST /v1/reviews` (section 6 record, verified against the reviewer's registered key).
- **Review in bulk.** `POST /v1/reviews/batch {reviews: [...]}`: one result per record.
- **Stats.** `GET /v1/stats` (schemas/stats.schema.json) counts public packs only: `packs` (coverage), `unique_outcomes`
  (distinct `outcome_id`; a pack without one counts alone), `levels` (packs per level), and `headline` =
  { `verified_outcomes_L2plus`, `human_verified_L3plus` }. A registry caps every claimed level by what it can check: L2 needs
  >= 3 recorded passing runs, L3/L4 a registry-recorded qualifying human review of the published version and evidence hash.
  The same effective level is reported everywhere (space reads, search, stats).
- **Clients** SHOULD send a descriptive `User-Agent` (e.g. `mytool/1.2`): some edge networks reject generic library defaults
  such as `Python-urllib/3.x` with 403.
- Errors are `{"error": "..."}` with 400/401/403/404/409/413/422.

## 9. Agent access (informative)

Clients SHOULD expose packs to agents with these MCP tools: `search_packs`, `get_pack`, `run_pack`, `check_pack`,
`push_pack`, `share`, `list_invites`, `accept_invite`, `reject_invite`, `review_pack`, `my_packs`. The read-only tools are
annotated as such. Tools that run code, publish or share say so in their descriptions and need the user's approval.

## 10. Conformance

- A **pack/space** conforms when `python3 conformance/run.py files <dir>` passes.
- A **registry** conforms when `python3 conformance/run.py registry <url>` passes (public behaviour: shapes, visibility,
  stats invariants, secret refusal, signatures, 404 for invisible things).
- A **client** conforms when the packs and spaces it writes pass `files` and it computes the same levels as
  `reference/packreader.py` on `examples/valid`.

`python3 conformance/run.py self-test` checks the suite itself: `examples/valid` must pass, and every case in `examples/invalid` must fail.

## 11. Versioning

This document is Pack Protocol 1.0.1, plus section 12 (repo packs), which is 1.1. 1.0.1 (2026-12-04) tightened section 6 before wide adoption: L2 needs 3 passing runs in
a row, reviews may sign `kind`, `mode` and `evidence_hash`, `authored_by` defines who wrote a pack, stats count public packs
only. Additive changes (new optional fields, endpoints) bump the minor version. Breaking
changes bump the major version, and schema `$id`s carry the version.

## 12. Repo packs (1.1)

Added in 1.1 (additive: 1.0 readers ignore `.logicpacks/`). A **repo pack** lives inside a code repository and says how
to run that repository locally (real keys or local mocks), what an agent must know before changing it, and what a change
may not touch. It needs no account to use.

```
.logicpacks/
  pack.yaml            REQUIRED  schemas/repo-pack.schema.json (kind: repo)
  rules.yaml           OPTIONAL  schemas/rules.schema.json (guardrails)
  skills/<name>/       OPTIONAL  Super Skills: SKILL.md (Agent Skills format) + refs.yaml (code references)
  demo/<service>.json  OPTIONAL  seed data for local mocks: {"<collection>": [records]}; made-up data only
  mocks.yaml           OPTIONAL  extra mock resources
  private/             NEVER committed (MUST be gitignored); see "Private part"
  .state/              NEVER committed: local mock state and logs
PACK.md                OPTIONAL  a pointer for people
AGENTS.md              SHOULD    carry a block between <!-- logicpacks:start --> and <!-- logicpacks:end -->
```

**pack.yaml.** `kind: repo`, `name`, `summary`, `run {setup, start, port, health_url | health_cmd, health_timeout}` (`${PORT}`
is substituted), `services[] {name, provider, key (env NAME), hosts, base_url_env, modes: [real, mock]}`, `pinned {commit}`,
`repo {url, default_branch}`, `private_part` (bool) and `registry {space, pack}` (optional). Key VALUES never appear (section 7).

**Running (`up`).** A client finds `.logicpacks/pack.yaml` by walking up from the working folder. For each service it uses
the real key when the person has one (own vault, or a grant whose overlay rules then apply) and a local mock otherwise, or as
the person chooses. A mock service MUST be stateful (a change survives a refresh and a restart until reset), seeded from
`demo/`, reachable on loopback only, and accept only mock keys (the reference client uses `lpmock_…`); its base URL goes in
`base_url_env`. The client runs `setup` once, then `start`, and waits until `health_url` answers 2xx. An expired grant falls
back to the mock with a message that says so.

**rules.yaml.** `protected[] {paths (globs: ** any depth, * one segment, a bare folder covers its contents), level: no-touch |
maintainer-review, why}`, `forbidden[] {pattern: "lockfile change" | "new dependency", or regex (on added lines), files, level:
failure | needs-approval | warning, why}`, `required_checks[] {name, run}`, `limits {max_files_changed, max_lines}`,
`agents {must_read, ask_before}`. `.logicpacks/**` and `PACK.md` are protected as maintainer-review by default.

**Checking a change.** A checker MUST read rules.yaml from the BASE of the change (the commit a pull request targets, or
HEAD for a local commit), never from the change itself, so a change cannot weaken the rules it is checked against. Findings
have a level: `failure` (no-touch path, failing forbidden rule, limits, a secret-looking value on an added line),
`needs-approval` (maintainer-review path; becomes informational when a maintainer approved, e.g. the `logicpacks:approved`
label), `warning` (stale skill reference) or `info`. Verdict: fail if any failure, else needs-approval if any, else pass.
Secret findings MUST carry only a masked form of the value. A CI integration SHOULD run the check on pull request code with
a read-only token and no secrets, and post comments from a separate job that never checks out or runs pull request code.

**Super Skills.** `skills/<name>/SKILL.md` follows the Agent Skills format (frontmatter `name` equal to the folder, lowercase
letters, digits and hyphens; `description` <= 1024 characters). `refs.yaml` lists `code[] {id, path, symbol, lines [a, b],
sha256, role}`. The referenced region is the `lines` span, re-located to the line that defines `symbol` when the code moved.
`sha256` is the hex SHA-256 of the region with trailing whitespace removed from each line and blank lines dropped, joined by
`\n`. A reference is **stale** when its file or symbol is gone or the hash differs; moving code without changing it is not stale.

**AGENTS.md block.** Generated from the pack: how to run it, protected paths with their why, forbidden changes, limits, the
Super Skills with their paths, and "run the check before you finish". Tools rewrite only the text between the markers.

**Private part.** Files a repo cannot hold (env files, schema dumps) go in `.logicpacks/private/` and are uploaded encrypted:
a fresh content key encrypts the folder, and that key is wrapped for each device of each person the owner granted (X25519
derived from the device's Ed25519 key). A registry stores ciphertext and wrapped keys only, answers 404 to anyone not
explicitly granted (public visibility does not count), and never lists private files in bundles, digests or search.

**Conformance.** `python3 conformance/run.py files <repo or .logicpacks>` validates a repo pack: schemas, skill frontmatter,
refs, demo files, the private folder being gitignored, and no secret values.
