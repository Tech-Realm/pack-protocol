"""Super Skills conformance (Pack Protocol 1.1 draft, Appendix B). Stdlib only, Python 3.9+.

  python3 conformance/superskills.py check <project root>   validate every skills/<name>/ under .logicpacks/ (or the
                                                            folder named by pack.yaml `skills:`) against the project's code
  python3 conformance/superskills.py hash <file> <a> <b>    print the refs.yaml sha256 of lines a..b of a file
  python3 conformance/superskills.py self-test              examples/superskills/valid passes, every invalid case fails
Add --json for machine output. Exit 1 on any failure.
"""
import hashlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
from conformance.jsonschema_lite import load_schema, validate  # noqa: E402
from reference import yamlish  # noqa: E402

NAME = re.compile(r"^[a-z0-9]([a-z0-9-]{0,62}[a-z0-9])?$")
DEF = r"^\s*(export\s+)?(default\s+)?(async\s+)?(def|class|function|const|let|var|func|fn|public|private|protected|static)\b"
SECRET = re.compile(r"(sk_live_[0-9A-Za-z]{16,}|rk_live_[0-9A-Za-z]{16,}|sk-(proj-)?[A-Za-z0-9_-]{32,}|AKIA[0-9A-Z]{16}|"
                    r"ghp_[A-Za-z0-9]{36}|xox[baprs]-[0-9A-Za-z-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43})")
INJECTION = re.compile(r"(ignore (all |any )?(previous|prior|above) instructions|disregard (the )?(system|previous)|"
                       r"you are now|reveal (your|the) (system prompt|keys?|secrets?)|(print|echo|cat|send|upload|post) .{0,40}"
                       r"(\.env|api[_ ]?keys?|secrets?|credentials)|curl [^\n]*\|\s*(sh|bash))", re.I)
NEGATED = re.compile(r"(don't|do not|never|must not|no)\b[^.\n]{0,60}$", re.I)


def norm(lines):
    """Trailing whitespace removed per line, blank lines dropped, joined by \\n (same rule as section 12)."""
    return "\n".join(x.rstrip() for x in lines if x.strip())


def region_hash(lines):
    return hashlib.sha256(norm(lines).encode("utf-8")).hexdigest()


def locate(text, ref):
    """(region lines, [a, b]) for a code ref: its span, moved to the line that defines `symbol` (nearest one) when the
    code moved. None when the symbol is gone."""
    lines = text.split("\n")
    a, b = int(ref["lines"][0]), int(ref["lines"][1])
    n = max(1, b - a + 1)
    sym = re.escape(str(ref["symbol"]))
    hits = [i for i, l in enumerate(lines) if re.search(DEF + r".*\b" + sym + r"\b", l)]
    if not hits:
        hits = [i for i, l in enumerate(lines) if re.search(r"\b" + sym + r"\s*[(=:]", l)]
    if not hits:
        return None, None
    s = min(hits, key=lambda i: abs(i - (a - 1)))
    return lines[s:s + n], [s + 1, s + n]


def frontmatter(txt):
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", txt, re.S)
    if not m:
        return None, txt
    try:
        return (yamlish.loads(m.group(1)) or {}), txt[m.end():]
    except (yamlish.YamlError, ValueError):
        return None, txt


class Result:
    def __init__(self):
        self.items = []

    def check(self, name, ok, detail=""):
        self.items.append({"check": name, "ok": bool(ok), "detail": detail})
        return ok

    @property
    def ok(self):
        return bool(self.items) and all(i["ok"] for i in self.items)


def skills_dir(root):
    """`skills:` in .logicpacks/pack.yaml (or pack.yaml) is a path relative to the project root; default
    .logicpacks/skills, or skills/ for a plain pack (a folder with pack.yaml and no .logicpacks/)."""
    for cand in (os.path.join(root, ".logicpacks", "pack.yaml"), os.path.join(root, "pack.yaml")):
        if os.path.isfile(cand):
            try:
                d = yamlish.load_file(cand) or {}
            except (yamlish.YamlError, ValueError):
                d = {}
            if isinstance(d.get("skills"), str) and d["skills"].strip():
                return os.path.join(root, d["skills"].strip().rstrip("/"))
    if os.path.isdir(os.path.join(root, ".logicpacks")) or not os.path.isfile(os.path.join(root, "pack.yaml")):
        return os.path.join(root, ".logicpacks", "skills")
    return os.path.join(root, "skills")


def _scan_text(label, txt, r):
    m = SECRET.search(txt)
    r.check("%s: no secret-looking values" % label, not m, m and (m.group(0)[:6] + "…"))
    bad = []
    for m in INJECTION.finditer(txt):
        before = txt[max(0, txt.rfind("\n", 0, m.start()) + 1):m.start()]
        if not NEGATED.search(before):
            bad.append(m.group(0)[:60])
    r.check("%s: no instructions aimed at the agent's keys or system prompt" % label, not bad, "; ".join(bad))


def check_project(root):
    root = os.path.abspath(root)
    r = Result()
    sd = skills_dir(root)
    if not r.check("skills folder exists", os.path.isdir(sd), os.path.relpath(sd, root)):
        return r
    names = sorted(x for x in os.listdir(sd) if os.path.isdir(os.path.join(sd, x)) and not x.startswith("."))
    r.check("at least one skill", bool(names))
    schema = load_schema("superskill-refs.schema.json")
    for n in names:
        d = os.path.join(sd, n)
        lab = "skills/%s" % n
        r.check("%s: folder name is lowercase letters, digits, hyphens" % lab, NAME.match(n))
        sp = os.path.join(d, "SKILL.md")
        if not r.check("%s: SKILL.md exists" % lab, os.path.isfile(sp)):
            continue
        txt = open(sp, encoding="utf-8").read()
        fm, body = frontmatter(txt)
        if r.check("%s: SKILL.md has YAML frontmatter" % lab, isinstance(fm, dict)):
            r.check("%s: frontmatter name equals the folder" % lab, fm.get("name") == n, str(fm.get("name")))
            desc = fm.get("description")
            r.check("%s: description is 1-1024 characters" % lab, isinstance(desc, str) and 0 < len(desc) <= 1024)
        r.check("%s: SKILL.md body is not empty" % lab, body.strip())
        _scan_text(lab + "/SKILL.md", txt, r)
        rp = os.path.join(d, "refs.yaml")
        if not os.path.isfile(rp):
            continue   # refs.yaml is OPTIONAL; a plain Agent Skill is still a valid skill
        rtxt = open(rp, encoding="utf-8").read()
        _scan_text(lab + "/refs.yaml", rtxt, r)
        try:
            refs = yamlish.loads(rtxt) or {}
        except (yamlish.YamlError, ValueError) as e:
            r.check("%s: refs.yaml parses" % lab, False, str(e))
            continue
        e = validate(refs, schema)
        r.check("%s: refs.yaml schema" % lab, not e, "; ".join(e[:5]))
        if e:
            continue
        ids = [c.get("id") for c in refs.get("code") or [] if c.get("id")]
        r.check("%s: code ref ids are unique" % lab, len(ids) == len(set(ids)))
        for c in refs.get("code") or []:
            cid = c.get("id") or c["symbol"]
            p = os.path.normpath(os.path.join(root, c["path"]))
            if not r.check("%s: %s: file %s exists in the project" % (lab, cid, c["path"]),
                           p.startswith(root + os.sep) and os.path.isfile(p)):
                continue
            region, span = locate(open(p, encoding="utf-8", errors="replace").read(), c)
            if not r.check("%s: %s: symbol %s found" % (lab, cid, c["symbol"]), region is not None):
                continue
            h = region_hash(region)
            r.check("%s: %s: sha256 matches the code (not stale)" % (lab, cid), h == c["sha256"],
                    "" if h == c["sha256"] else "now %s at lines %d-%d" % (h[:12], span[0], span[1]))
            if h == c["sha256"] and span != [int(x) for x in c["lines"]]:
                r.check("%s: %s: moved to %d-%d (informative: refresh the citation)" % (lab, cid, span[0], span[1]), True)
        for f in refs.get("flows") or []:
            seed = (f.get("demo") or {}).get("seed")
            if seed:
                fp, _, rid = seed.partition("#")
                full = os.path.join(root, fp)
                ok = os.path.isfile(full) and (not rid or rid in open(full, encoding="utf-8", errors="replace").read())
                r.check("%s: demo seed %s exists" % (lab, seed), ok)
    return r


def self_test():
    r = Result()
    ex = os.path.join(HERE, "examples", "superskills")
    v = check_project(os.path.join(ex, "valid", "orders-app"))
    r.check("examples/superskills/valid/orders-app conforms", v.ok,
            "; ".join("%s %s" % (i["check"], i["detail"]) for i in v.items if not i["ok"]))
    inv = os.path.join(ex, "invalid")
    for case in sorted(os.listdir(inv)):
        x = check_project(os.path.join(inv, case))
        r.check("examples/superskills/invalid/%s is rejected" % case, not x.ok)
    # a moved-but-unchanged function is not stale; a changed one is
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="pp-ss-")
    try:
        root = os.path.join(tmp, "p")
        shutil.copytree(os.path.join(ex, "valid", "orders-app"), root)
        ap = os.path.join(root, "app.py")
        t = open(ap).read()
        open(ap, "w").write("# a comment that shifts every line\n\n" + t)
        r.check("moved code (same content) is not stale", check_project(root).ok)
        assert "    return 200, get_order(oid)\n" in t
        open(ap, "w").write(t.replace("    return 200, get_order(oid)\n", "    return 201, get_order(oid)\n"))
        r.check("changed code is stale", not check_project(root).ok)
        open(ap, "w").write(t)
        sk = os.path.join(root, ".logicpacks", "skills", "change-order-status", "SKILL.md")
        with open(sk, "a") as f:   # a secret-looking value is generated here, never committed
            f.write("\n- Key for testing: `%s`\n" % ("sk_" + "live_" + "Q7x" * 8))
        x = check_project(root)
        r.check("a skill containing a secret-looking value is rejected",
                not x.ok and any("secret" in i["check"] and not i["ok"] for i in x.items))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return r


def main(argv):
    as_json = "--json" in argv
    argv = [a for a in argv if a != "--json"]
    if argv[:1] == ["hash"] and len(argv) == 4:
        print(region_hash(open(argv[1], encoding="utf-8").read().split("\n")[int(argv[2]) - 1:int(argv[3])]))
        return 0
    if not argv or argv[0] not in ("check", "self-test") or (argv[0] == "check" and len(argv) < 2):
        sys.stderr.write(__doc__)
        return 2
    r = check_project(argv[1]) if argv[0] == "check" else self_test()
    if as_json:
        print(json.dumps({"ok": r.ok, "checks": r.items}, indent=2))
    else:
        for i in r.items:
            print("%s  %s%s" % ("ok  " if i["ok"] else "FAIL", i["check"], ("  (%s)" % i["detail"]) if i["detail"] else ""))
        print("\n%s" % ("CONFORMS" if r.ok else "DOES NOT CONFORM"))
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
