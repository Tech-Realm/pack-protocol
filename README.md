# Pack Protocol

**[LogicPacks](https://logicpacks.io): deterministic sharing for agentic codebases.** Share a repo your teammate (or their agent) can run locally, with the same environment, rules and access every time; real keys never leave the owner's machine. Pack Protocol is its open spec.

An open format for **packs**: tested recipes (spec + code + outcome checks) that let any AI agent finish a job and prove it.
Packs live in spaces, can be chained into workflows, and carry evidence and verification levels from L0 (catalogued) to
L4 (reproducible). Registries list and share them over a small HTTP API.

- [PROTOCOL.md](PROTOCOL.md): the spec (Pack Protocol 1.0)
- [schemas/](schemas): JSON Schemas for pack.yaml, space.yaml, workflow.yaml, checks.yaml, reviews, run evidence, levels, stats
- [openapi.json](openapi.json): registry API
- [conformance/](conformance): test suite for packs, spaces, clients and registries
- [reference/](reference): tiny reference reader (parses packs, computes levels; Python stdlib only)
- [examples/](examples): valid and invalid packs
- Super Skills (1.1 draft, Appendix B): `schemas/superskill-refs.schema.json`, `conformance/superskills.py`, `examples/superskills/`

```sh
python3 conformance/run.py files ./my-space              # does my space conform?
python3 conformance/run.py files ./my-repo               # a repo pack (.logicpacks/, section 12)
python3 conformance/run.py registry https://api.logicpacks.io
python3 conformance/run.py self-test
python3 conformance/superskills.py check ./my-repo     # are my Super Skills valid and not stale?
python3 -m reference.packreader examples/valid/demo-space
```

Python 3.9+, no dependencies. Licence: Apache-2.0. Reference implementation: LogicPacks (`lp`, https://logicpacks.io).

## Implementations welcome

Any agent, IDE, client or registry can implement Pack Protocol: read packs from a space, run their checks, or serve the
registry API in `openapi.json`. Run the conformance suite against your implementation and open an issue to have it listed
here. The reference implementation's command line tool (`lp`) and LogicPacks keys are open source under Apache-2.0:
https://github.com/Tech-Realm/logicpacks-cli. This repository (spec, schemas, conformance suite, reference reader) is
open source too; the registry at api.logicpacks.io is hosted by LogicPacks.
