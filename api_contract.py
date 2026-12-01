import json
import sys

spec = json.load(
    open(sys.argv[1] if len(sys.argv) > 1 else "openapi.json", encoding="utf-8")
)
S = spec.get("components", {}).get("schemas", {})


def t(p):
    if not isinstance(p, dict):
        return "?"
    if "$ref" in p:
        return p["$ref"].split("/")[-1]
    if "anyOf" in p:
        return "|".join(t(x) for x in p["anyOf"])
    if p.get("type") == "array":
        return "list[" + t(p.get("items", {})) + "]"
    return p.get("type", "?")


def refs(x, out):
    if isinstance(x, dict):
        if "$ref" in x:
            out.add(x["$ref"].split("/")[-1])
        for v in x.values():
            refs(v, out)
    elif isinstance(x, list):
        for v in x:
            refs(v, out)


def fields(n):
    s = S.get(n, {})
    req = set(s.get("required", []))
    return ", ".join(
        f"{k}{'*' if k in req else ''}:{t(v)}"
        for k, v in s.get("properties", {}).items()
    )


used = set()
for path in sorted(spec.get("paths", {})):
    for m, op in spec["paths"][path].items():
        if m not in ("get", "post", "put", "patch", "delete"):
            continue
        print(m.upper(), path)
        for ct, c in op.get("requestBody", {}).get("content", {}).items():
            refs(c.get("schema", {}), used)
            print("    body", ct, t(c.get("schema", {})))
        ps = [p["name"] + "(" + p["in"] + ")" for p in op.get("parameters", [])]
        if ps:
            print("    params", ", ".join(ps))
        for code, r in op.get("responses", {}).items():
            if code.startswith("2"):
                for c in r.get("content", {}).values():
                    refs(c.get("schema", {}), used)
                    print("   ", code, t(c.get("schema", {})))

seen, queue = set(), sorted(used)
while queue:
    n = queue.pop()
    if n in seen or n not in S:
        continue
    seen.add(n)
    nested = set()
    refs(S[n], nested)
    queue.extend(nested - seen)

print("\nSCHEMAS")
for n in sorted(seen):
    if n not in ("HTTPValidationError", "ValidationError"):
        print(" ", n + ":", fields(n))
