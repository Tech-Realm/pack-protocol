# Pack Protocol

**[LogicPacks](https://logicpacks.io) is the open capability layer for AI agents: verified, reusable outcomes your agent can use, free, with no sign-up.** Pack Protocol is its open spec. Tell your agent "use logicpacks.io to …" and it reads https://logicpacks.io/setup.md.

An open format for **packs**: tested recipes (spec + code + outcome checks) that let any AI agent finish a job and prove it.
Packs live in spaces, can be chained into workflows, and carry evidence and verification levels from L0 (catalogued) to
L4 (reproducible). Registries list and share them over a small HTTP API.

- [PROTOCOL.md](PROTOCOL.md): the spec (Pack Protocol 1.0)
- [schemas/](schemas): JSON Schemas for pack.yaml, space.yaml, workflow.yaml, checks.yaml, reviews, run evidence, levels, stats
- [openapi.json](openapi.json): registry API
- [conformance/](conformance): test suite for packs, spaces, clients and registries
- [reference/](reference): tiny reference reader (parses packs, computes levels; Python stdlib only)
- [examples/](examples): valid and invalid packs

```sh
python3 conformance/run.py files ./my-space              # does my space conform?
python3 conformance/run.py files ./my-repo               # a repo pack (.logicpacks/, section 12)
python3 conformance/run.py registry https://api.logicpacks.io
python3 conformance/run.py self-test
python3 -m reference.packreader examples/valid/demo-space
```

Python 3.9+, no dependencies. Licence: Apache-2.0. Reference implementation: LogicPacks (`lp`, https://logicpacks.io).

## Implementations welcome

Any agent, IDE, client or registry can implement Pack Protocol: read packs from a space, run their checks, or serve the
registry API in `openapi.json`. Run the conformance suite against your implementation and open an issue to have it listed
here. The reference implementation's command line tool (`lp`) and registry server are free to use but not open source yet;
this repository (spec, schemas, conformance suite, reference reader) is.
