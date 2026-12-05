"""Pack Protocol 1.0/1.1 conformance suite (stdlib only, Python 3.9+).

  python3 conformance/run.py files <dir>        validate a pack, a space, a folder of spaces, or a repo pack (a repo, or its
                                                .logicpacks/ folder; section 12) (exit 1 on any failure)
  python3 conformance/run.py registry <url>     check a registry's public HTTP behaviour (no account needed)
  python3 conformance/run.py self-test          the suite checks itself against examples/ (valid passes, invalid fails)
Add --json for machine output.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from conformance.jsonschema_lite import load_schema, validate  # noqa: E402
from reference import packreader, yamlish  # noqa: E402

SPEC_HEADINGS = {"goal": ("goal",), "steps": ("steps",), "edge cases": ("edge cases", "gotchas"),
                 "don'ts": ("don'ts", "donts", "do not", "never")}
# A minimal set of secret shapes every conforming client and registry must refuse (PROTOCOL.md 7).
SECRETS = [re.compile(x) for x in (r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}", r"\bgh[pousr]_[A-Za-z0-9]{36}\b",
                                    r"\bAKIA[0-9A-Z]{16}\b", r"\bxox[abposr]-[A-Za-z0-9-]{10,}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
                                    r"\b(?:sk|rk)_live_[A-Za-z0-9]{16,}")]
ALLOW = re.compile(r"lp_sealed_[0-9a-f]{20}")


class Result:
    def __init__(self):
        self.items = []

    def check(self, name, ok, detail=""):
        self.items.append({"check": name, "ok": bool(ok), "detail": detail})
        return ok

    @property
    def ok(self):
        return all(i["ok"] for i in self.items)


def _load(path, r):
    try:
        return packreader.load(path)
    except (yamlish.YamlError, ValueError) as e:
        r.check("parse %s" % path, False, str(e))
        return None


def check_secrets(root, r, skip=()):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if not x.startswith(".") and x not in skip]
        for f in files:
            p = os.path.join(d, f)
            try:
                txt = open(p, encoding="utf-8").read()
            except (OSError, UnicodeDecodeError):
                continue
            for rx in SECRETS:
                m = rx.search(ALLOW.sub("", txt))
                if m and "lp-scan: allow" not in txt[max(0, m.start() - 200):m.end() + 200]:
                    r.check("no secret values in %s" % os.path.relpath(p, root), False, "matches %s" % rx.pattern)
                    break


def check_pack(d, space, r):
    rel = os.path.basename(d)
    pd = _load(os.path.join(d, "pack.yaml"), r)
    if pd is None:
        return
    r.check("%s: pack.yaml schema" % rel, not validate(pd, load_schema("pack.schema.json")), "; ".join(validate(pd, load_schema("pack.schema.json"))))
    r.check("%s: name equals folder" % rel, pd.get("name") == os.path.basename(d), "%r vs %r" % (pd.get("name"), os.path.basename(d)))
    spec = os.path.join(d, "spec", "SPEC.md")
    if r.check("%s: spec/SPEC.md exists" % rel, os.path.isfile(spec)):
        heads = [re.sub(r"[^a-z' ]", "", h.lower()).strip() for h in re.findall(r"^#+\s*(.+)$", open(spec, encoding="utf-8").read(), re.M)]
        for k, alts in SPEC_HEADINGS.items():
            r.check("%s: SPEC.md has '%s'" % (rel, k), any(h.startswith(a) for h in heads for a in alts))
    r.check("%s: spec/source.md exists" % rel, os.path.isfile(os.path.join(d, "spec", "source.md")))
    ck = os.path.join(d, "outcome", "checks.yaml")
    if r.check("%s: outcome/checks.yaml exists" % rel, os.path.isfile(ck)):
        c = _load(ck, r)
        if c is not None:
            e = validate(c, load_schema("checks.schema.json"))
            r.check("%s: checks.yaml schema" % rel, not e, "; ".join(e))
            names = [x.get("name") for x in c.get("checks") or [] if isinstance(x, dict)]
            r.check("%s: check names unique" % rel, len(names) == len(set(names)))
    wf = os.path.join(d, "workflow.yaml")
    if os.path.isfile(wf):
        w = _load(wf, r)
        if w is not None:
            e = validate(w, load_schema("workflow.schema.json"))
            r.check("%s: workflow.yaml schema" % rel, not e, "; ".join(e))
            seen, outs = set(), {}
            for i, st in enumerate(w.get("steps") or []):
                sid = st.get("id") or "step%d" % (i + 1)
                for ref in re.findall(r"\$\{\{\s*steps\.([a-z0-9-]+)\.outputs\.([A-Z0-9_]+)\s*\}\}", json.dumps(st.get("with") or {})):
                    r.check("%s: step %s references earlier declared output %s.%s" % (rel, sid, *ref),
                            ref[0] in seen and ref[1] in outs.get(ref[0], ()))
                r.check("%s: step id %s unique" % (rel, sid), sid not in seen)
                seen.add(sid)
                outs[sid] = st.get("outputs") or []
    env = set(((pd.get("needs") or {}).get("env")) or [])
    if space is not None:
        declared = {e.get("name") for e in space.get("env") or [] if isinstance(e, dict)}
        r.check("%s: needs.env declared in space.yaml env" % rel, env <= declared, "missing: %s" % sorted(env - declared))
    for rt in pd.get("routes") or []:
        renv = set(((rt.get("needs") or {}).get("env")) or [])
        r.check("%s: route %s env is in needs.env" % (rel, rt.get("id")), renv <= env, "extra: %s" % sorted(renv - env))
    res = os.path.join(d, "outcome", "results.json")
    if os.path.isfile(res):
        x = _load(res, r)
        e = validate(x, load_schema("run-evidence.schema.json")) if x is not None else ["unreadable"]
        r.check("%s: results.json schema" % rel, not e, "; ".join(e))
    rd = os.path.join(d, "outcome", "reviews")
    if os.path.isdir(rd):
        for f in sorted(os.listdir(rd)):
            rv = _load(os.path.join(rd, f), r)
            if rv is None:
                continue
            e = validate(rv, load_schema("review.schema.json"))
            r.check("%s: review %s schema" % (rel, f), not e, "; ".join(e))
            r.check("%s: review %s signature" % (rel, f), packreader.review_valid(rv))
    for d2, _, files in os.walk(d):
        for f in files:
            p = os.path.join(d2, f)
            if os.path.getsize(p) > 1024 * 1024:
                r.check("%s: no file over 1 MB" % rel, False, os.path.relpath(p, d))


SKILL_NAME = re.compile(r"^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$")


def _frontmatter(txt):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", txt, re.S)
    if not m:
        return None
    try:
        return yamlish.loads(m.group(1)) or {}
    except (yamlish.YamlError, ValueError):
        return None


def _is_repo_pack(d):
    p = os.path.join(d, "pack.yaml")
    if not os.path.isfile(p):
        return False
    try:
        return (packreader.load(p) or {}).get("kind") == "repo"
    except (yamlish.YamlError, ValueError):
        return False


def check_repo_pack(d, r):
    """Section 12: a repo pack folder (.logicpacks/)."""
    rel = "repo pack"
    pd = _load(os.path.join(d, "pack.yaml"), r)
    if pd is None:
        return
    e = validate(pd, load_schema("repo-pack.schema.json"))
    r.check("%s: pack.yaml schema" % rel, not e, "; ".join(e))
    rp = os.path.join(d, pd.get("rules") or "rules.yaml")
    if os.path.isfile(rp):
        rd = _load(rp, r)
        if rd is not None:
            e = validate(rd, load_schema("rules.schema.json"))
            r.check("%s: rules.yaml schema" % rel, not e, "; ".join(e))
            for i, f in enumerate(rd.get("forbidden") or []):
                if isinstance(f, dict) and f.get("regex"):
                    try:
                        re.compile(f["regex"])
                        ok = True
                    except re.error:
                        ok = False
                    r.check("%s: forbidden[%d].regex compiles" % (rel, i), ok)
    names = [s.get("name") for s in pd.get("services") or [] if isinstance(s, dict)]
    r.check("%s: service names unique" % rel, len(names) == len(set(names)))
    sd = os.path.join(d, (pd.get("skills") or "skills/").rstrip("/"))
    for n in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
        sk = os.path.join(sd, n, "SKILL.md")
        if not os.path.isdir(os.path.join(sd, n)):
            continue
        if not r.check("%s: skills/%s/SKILL.md exists" % (rel, n), os.path.isfile(sk)):
            continue
        fm = _frontmatter(open(sk, encoding="utf-8").read())
        r.check("%s: skills/%s SKILL.md frontmatter (name, description)" % (rel, n),
                isinstance(fm, dict) and bool(fm.get("name")) and bool(fm.get("description")))
        if isinstance(fm, dict):
            r.check("%s: skills/%s name equals folder and is a valid skill name" % (rel, n),
                    fm.get("name") == n and bool(SKILL_NAME.match(str(fm.get("name")))), str(fm.get("name")))
            r.check("%s: skills/%s description <= 1024 chars" % (rel, n), len(str(fm.get("description") or "")) <= 1024)
        refs = os.path.join(sd, n, "refs.yaml")
        if os.path.isfile(refs):
            rf = _load(refs, r)
            if rf is not None:
                code = rf.get("code") or []
                r.check("%s: skills/%s refs.yaml code entries have a path" % (rel, n),
                        isinstance(code, list) and all(isinstance(c, dict) and c.get("path") for c in code))
                r.check("%s: skills/%s refs.yaml sha256 values are hex" % (rel, n),
                        all(re.fullmatch(r"[0-9a-f]{64}", str(c["sha256"])) for c in code if isinstance(c, dict) and c.get("sha256")))
    dd = os.path.join(d, (pd.get("demo") or "demo/").rstrip("/"))
    for f in sorted(os.listdir(dd)) if os.path.isdir(dd) else []:
        if f.endswith(".json"):
            try:
                ok = isinstance(json.load(open(os.path.join(dd, f), encoding="utf-8")), dict)
            except ValueError:
                ok = False
            r.check("%s: demo/%s is a JSON object of collections" % (rel, f), ok)
    gi = os.path.join(os.path.dirname(d), ".gitignore")
    if os.path.basename(d) == ".logicpacks" and os.path.isfile(gi):
        r.check("%s: .logicpacks/private/ is gitignored" % rel, ".logicpacks/private" in open(gi, encoding="utf-8").read())
    for d2, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x not in ("private", ".state")]
        for f in files:
            p = os.path.join(d2, f)
            if os.path.getsize(p) > 1024 * 1024:
                r.check("%s: no file over 1 MB" % rel, False, os.path.relpath(p, d))
    check_secrets(d, r, skip=("private", ".state"))


def run_files(root):
    r = Result()
    root = os.path.abspath(root)
    if _is_repo_pack(root) or _is_repo_pack(os.path.join(root, ".logicpacks")):
        check_repo_pack(root if _is_repo_pack(root) else os.path.join(root, ".logicpacks"), r)
        return r
    spaces = []
    for d, dirs, files in os.walk(root):
        if ".logicpacks" in dirs and _is_repo_pack(os.path.join(d, ".logicpacks")):
            check_repo_pack(os.path.join(d, ".logicpacks"), r)
        dirs[:] = [x for x in dirs if not x.startswith(".")]
        if "space.yaml" in files:
            spaces.append(d)
    covered = set()
    for s in spaces:
        sd = _load(os.path.join(s, "space.yaml"), r)
        for f in ("README.md", "AGENTS.md"):
            r.check("%s: %s at the space root" % (os.path.basename(s), f), os.path.isfile(os.path.join(s, f)))
        if sd is not None:
            e = validate(sd, load_schema("space.schema.json"))
            r.check("%s: space.yaml schema" % os.path.basename(s), not e, "; ".join(e))
        for p in packreader.find_packs(s):
            covered.add(p)
            check_pack(p, sd, r)
    for p in packreader.find_packs(root):
        if p not in covered:
            check_pack(p, None, r)
    if not r.items:
        r.check("found a pack or space", False, root)
    check_secrets(root, r)
    return r


def _http(method, url, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=dict({"User-Agent": "pack-protocol-conformance/1.0",
                                                                           "Content-Type": "application/json"}, **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            return e.code, json.loads(e.read() or b"null")
        except ValueError:
            return e.code, None


def run_registry(base):
    base = base.rstrip("/")
    r = Result()
    st, d = _http("GET", base + "/v1/health")
    r.check("GET /v1/health -> 200 {ok: true}", st == 200 and isinstance(d, dict) and d.get("ok") is True, str(d)[:200])
    st, d = _http("GET", base + "/v1/categories")
    r.check("GET /v1/categories -> {categories: [{category, spaces}]}", st == 200 and isinstance(d.get("categories"), list)
            and all("category" in c and "spaces" in c for c in d["categories"]), str(d)[:200])
    st, d = _http("GET", base + "/v1/spaces")
    ok = st == 200 and isinstance(d.get("spaces"), list)
    r.check("GET /v1/spaces -> {spaces: [...]}", ok, str(d)[:200])
    if ok:
        r.check("anonymous /v1/spaces lists only public-approved spaces",
                all(s.get("visibility") == "public-approved" for s in d["spaces"]), str([s.get("visibility") for s in d["spaces"]])[:200])
    st, d = _http("GET", base + "/v1/packs?q=")
    ok = st == 200 and isinstance(d.get("packs"), list)
    r.check("GET /v1/packs -> {packs: [...]}", ok, str(d)[:200])
    if ok:
        r.check("packs carry space, name, version", all({"space", "name", "version"} <= set(p) for p in d["packs"]))
        r.check("pack verification is L0-L4 when present", all(p.get("verification") in (None, "L0", "L1", "L2", "L3", "L4") for p in d["packs"]))
    st, d = _http("GET", base + "/v1/stats")
    e = validate(d, load_schema("stats.schema.json")) if st == 200 else ["status %d" % st]
    r.check("GET /v1/stats matches stats.schema.json", not e, "; ".join(e))
    if not e:
        lv = d["levels"]
        r.check("stats: levels sum to packs", sum(lv.values()) == d["packs"], "%s vs %d" % (lv, d["packs"]))
        r.check("stats: headline L3+ <= L2+ <= unique_outcomes",
                d["headline"]["human_verified_L3plus"] <= d["headline"]["verified_outcomes_L2plus"] <= d["unique_outcomes"])
    fake = "gh" + "p_" + "Zq8" * 12
    st, d = _http("GET", base + "/v1/packs?q=" + urllib.parse.quote(fake))
    r.check("query with a secret-looking value -> 422", st == 422, "got %d" % st)
    st, d = _http("POST", base + "/v1/spaces", {"id": "conformance-probe", "category": "testing", "title": "x"})
    r.check("unsigned POST /v1/spaces -> 401", st == 401, "got %d" % st)
    st, d = _http("POST", base + "/v1/spaces", {"id": "conformance-probe", "category": "testing", "description": fake})
    r.check("body with a secret-looking value -> 422 (or 401 before scanning)", st in (422, 401), "got %d" % st)
    st, d = _http("POST", base + "/v1/invites", {"to": "nobody", "kind": "pack", "target": "x/y"})
    r.check("unsigned POST /v1/invites -> 401", st == 401, "got %d" % st)
    st, d = _http("GET", base + "/v1/spaces/conformance-no-such-space-0")
    r.check("unknown space -> 404 {error}", st == 404 and isinstance(d, dict) and "error" in d, "got %d %s" % (st, d))
    st, d = _http("GET", base + "/v1/spaces/x/packs/y/bundle")
    r.check("bundle of an invisible/unknown pack -> 404", st == 404, "got %d" % st)
    st, d = _http("POST", base + "/v1/spaces", {"id": "conformance-probe"}, {"X-LP-User": "nobody", "X-LP-Time": "1", "X-LP-Sig": "AAAA"})
    r.check("stale/forged signature -> 401", st == 401, "got %d" % st)
    return r


def self_test():
    r = Result()
    ex = os.path.join(HERE, "examples")
    v = run_files(os.path.join(ex, "valid"))
    r.check("examples/valid conforms", v.ok, "; ".join("%s %s" % (i["check"], i["detail"]) for i in v.items if not i["ok"]))
    lv = packreader.read(os.path.join(ex, "valid", "demo-space"))
    want = {p["name"]: p["level"] for p in lv["packs"]}
    r.check("reference reader computes levels (L0, L2, L3)", want == {"catalogued-only": "L0", "checked": "L2", "reviewed": "L3"}, str(want))
    rv = run_files(os.path.join(ex, "valid", "repo-pack"))
    r.check("examples/valid/repo-pack conforms (section 12)", rv.ok and any("repo pack" in i["check"] for i in rv.items),
            "; ".join("%s %s" % (i["check"], i["detail"]) for i in rv.items if not i["ok"]))
    inv = os.path.join(ex, "invalid")
    for case in sorted(os.listdir(inv)):
        x = run_files(os.path.join(inv, case))
        r.check("examples/invalid/%s is rejected" % case, not x.ok)
    # a secret-looking value is generated here, never committed
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="pp-secret-")
    try:
        shutil.copytree(os.path.join(ex, "valid", "demo-space"), os.path.join(tmp, "demo-space"))
        with open(os.path.join(tmp, "demo-space", "checked", "code", "config.py"), "w") as f:
            f.write('API_KEY = "%s"\n' % ("sk-" + "proj-" + "Q7x" * 10))
        x = run_files(tmp)
        r.check("a pack containing a secret-looking value is rejected",
                not x.ok and any(i["check"].startswith("no secret values") and not i["ok"] for i in x.items))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return r


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if not argv or argv[0] not in ("files", "registry", "self-test") or (argv[0] != "self-test" and len(argv) < 2):
        print(__doc__)
        return 2
    r = {"files": lambda: run_files(argv[1]), "registry": lambda: run_registry(argv[1]), "self-test": self_test}[argv[0]]()
    if as_json:
        print(json.dumps({"ok": r.ok, "checks": r.items}, indent=2))
    else:
        for i in r.items:
            print("%s  %s%s" % ("PASS" if i["ok"] else "FAIL", i["check"], ("  (%s)" % i["detail"]) if (i["detail"] and not i["ok"]) else ""))
        print("%s: %d/%d passed" % ("CONFORMS" if r.ok else "DOES NOT CONFORM", sum(i["ok"] for i in r.items), len(r.items)))
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
