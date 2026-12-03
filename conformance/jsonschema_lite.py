"""Minimal JSON Schema (2020-12 subset) validator used by the conformance suite: type, enum, const, pattern, minLength,
maxLength, minimum, maximum, required, properties, additionalProperties, items, minItems, anyOf, oneOf, $ref (to the
schemas folder). Enough for the Pack Protocol schemas; not a general validator."""
import json
import os
import re

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://logicpacks.io/protocol/1.0/schemas/"
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "null": type(None)}


def load_schema(name):
    with open(os.path.join(HERE, "schemas", name), encoding="utf-8") as f:
        return json.load(f)


def _type_ok(v, t):
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    return isinstance(v, TYPES[t])


def validate(v, s, path="$"):
    errs = []
    if "$ref" in s:
        return validate(v, load_schema(s["$ref"].replace(BASE, "")), path)
    t = s.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not any(_type_ok(v, x) for x in ts):
            return ["%s: expected %s" % (path, "|".join(ts))]
    if "enum" in s and v not in s["enum"]:
        errs.append("%s: %r not in %s" % (path, v, s["enum"]))
    if isinstance(v, str):
        if "pattern" in s and not re.search(s["pattern"], v):
            errs.append("%s: %r does not match %s" % (path, v, s["pattern"]))
        if len(v) < s.get("minLength", 0):
            errs.append("%s: shorter than %d" % (path, s["minLength"]))
        if "maxLength" in s and len(v) > s["maxLength"]:
            errs.append("%s: longer than %d" % (path, s["maxLength"]))
    if _type_ok(v, "number"):
        if "minimum" in s and v < s["minimum"]:
            errs.append("%s: below %s" % (path, s["minimum"]))
        if "maximum" in s and v > s["maximum"]:
            errs.append("%s: above %s" % (path, s["maximum"]))
    if isinstance(v, dict):
        for k in s.get("required", []):
            if k not in v:
                errs.append("%s: missing %s" % (path, k))
        props = s.get("properties", {})
        for k, x in v.items():
            if k in props:
                errs += validate(x, props[k], "%s.%s" % (path, k))
            elif isinstance(s.get("additionalProperties"), dict):
                errs += validate(x, s["additionalProperties"], "%s.%s" % (path, k))
            elif s.get("additionalProperties") is False:
                errs.append("%s: unexpected %s" % (path, k))
    if isinstance(v, list):
        if len(v) < s.get("minItems", 0):
            errs.append("%s: needs at least %d item(s)" % (path, s["minItems"]))
        if "items" in s:
            for i, x in enumerate(v):
                errs += validate(x, s["items"], "%s[%d]" % (path, i))
    if "anyOf" in s and not any(not validate(v, x, path) for x in s["anyOf"]):
        errs.append("%s: matches none of anyOf" % path)
    if "oneOf" in s and sum(1 for x in s["oneOf"] if not validate(v, x, path)) != 1:
        errs.append("%s: must match exactly one of oneOf" % path)
    return errs
