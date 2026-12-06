# Security policy

## Reporting a vulnerability

Email **security@logicpacks.io**, or open a private report through GitHub's "Report a vulnerability" button on this
repository (Security tab). Please don't open a public issue for a vulnerability.

Include what you found, the protocol version or commit, and steps or a proof of concept. Please give us a reasonable
time to fix it before you publish. We aim to answer new reports within a week, keep you updated, and credit you if you
want.

The machine-readable contact is at https://logicpacks.io/.well-known/security.txt.

## Scope

In scope: this repository, that is the Pack Protocol specification (`PROTOCOL.md`), the JSON Schemas, the registry API
description (`openapi.json`), the reference code and the conformance suite. Especially:

- a flaw in the protocol that lets a pack, grant or ticket be forged, replayed or used beyond what its owner allowed
- a schema or conformance check that accepts something the specification forbids
- a design weakness that would expose a key value to a guest, an agent or a registry that follows the specification

Vulnerabilities in the `lp` CLI and LogicPacks keys belong in https://github.com/Tech-Realm/logicpacks-cli (same
address, see its SECURITY.md). Reports about the hosted services (api.logicpacks.io, mcp.logicpacks.io, logicpacks.io)
are welcome at the same address.

## Supported versions

The latest published version of the protocol on the default branch gets security fixes.
