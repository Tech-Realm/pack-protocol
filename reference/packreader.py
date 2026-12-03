"""Pack Protocol 1.0 reference reader (stdlib only).

    python3 -m reference.packreader <pack-or-space-dir>     # prints JSON: packs with their computed level

Reads pack.yaml / space.yaml / outcome/results.json / outcome/reviews/*.yaml and computes the verification level exactly as
PROTOCOL.md section 6 defines it. It does not run anything.
"""
import base64
import json
import os
import sys

from . import ed25519, yamlish

REVIEW_FIELDS = ("pack", "space", "version", "reviewer", "date", "verdict", "notes", "evidence", "run")
MIN_NOTES = 30


def _b64d(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def load(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        txt = f.read()
    return json.loads(txt) if path.endswith(".json") else yamlish.loads(txt)


def review_valid(r):
    try:
        msg = json.dumps({k: r.get(k) for k in REVIEW_FIELDS}, sort_keys=True, separators=(",", ":")).encode()
        return ed25519.verify(_b64d(r["pubkey"]), msg, _b64d(r["sig"]))
    except Exception:
        return False


def author(pack, space):
    return str(pack.get("author") or (space or {}).get("owner") or "")


def level(pack_dir, space=None, registered_keys=None):
    """registered_keys: optional {handle: [pubkey b64url]} to also require the review key to belong to the reviewer."""
    pd = load(os.path.join(pack_dir, "pack.yaml")) or {}
    v = str(pd.get("version"))
    res = (load(os.path.join(pack_dir, "outcome", "results.json")) or {}).get(v)
    rdir = os.path.join(pack_dir, "outcome", "reviews")
    revs = []
    if os.path.isdir(rdir):
        for f in sorted(os.listdir(rdir)):
            if f.endswith((".yaml", ".yml", ".json")):
                try:
                    revs.append(load(os.path.join(rdir, f)) or {})
                except Exception:
                    pass
    a = author(pd, space)
    approvals = [r for r in revs if str(r.get("version")) == v and r.get("verdict") == "approve" and r.get("reviewer") != a
                 and len(str(r.get("notes") or "").strip()) >= MIN_NOTES and review_valid(r)
                 and (registered_keys is None or r.get("pubkey") in registered_keys.get(r.get("reviewer"), []))]
    hist = (res or {}).get("history") or ([res] if res else [])
    ok = [h for h in hist if h.get("ok")]
    reproducible = len({h.get("inputs") for h in ok}) >= 3 and len({h.get("env") for h in ok}) >= 2
    if not res:
        n = 0
    elif not res.get("ok"):
        n = 1
    elif not approvals:
        n = 2
    else:
        n = 4 if reproducible else 3
    return {"level": "L%d" % n, "approvals": [r["reviewer"] for r in approvals], "reliability": {"ok": len(ok), "total": len(hist)}}


def find_packs(root):
    out = []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        if "pack.yaml" in files:
            out.append(d)
    return sorted(out)


def read(root):
    space = load(os.path.join(root, "space.yaml"))
    packs = []
    for d in find_packs(root):
        pd = load(os.path.join(d, "pack.yaml")) or {}
        lv = level(d, space)
        packs.append({"name": pd.get("name"), "version": str(pd.get("version")), "summary": pd.get("summary"),
                      "outcome_id": pd.get("outcome_id"), "needs": pd.get("needs"), "routes": [r.get("id") for r in pd.get("routes") or []],
                      "workflow": os.path.exists(os.path.join(d, "workflow.yaml")), **lv})
    return {"space": space, "packs": packs}


if __name__ == "__main__":
    print(json.dumps(read(sys.argv[1] if len(sys.argv) > 1 else "."), indent=2))
