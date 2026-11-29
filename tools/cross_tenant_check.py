import sys
import uuid

import requests

BASE = "http://localhost:8000"
PDF = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
failures = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  -> " + detail))
    if not ok:
        failures.append(name)


def register(tag):
    email = "xt_%s_%s@example.com" % (tag, uuid.uuid4().hex[:8])
    r = requests.post(
        BASE + "/auth/register",
        json={
            "organization_name": "XT " + tag,
            "email": email,
            "password": "xt-" + uuid.uuid4().hex,
        },
    )
    r.raise_for_status()
    return {"Authorization": "Bearer " + r.json()["access_token"]}


a = register("A")
b = register("B")

up = requests.post(
    BASE + "/invoices/upload",
    headers=a,
    files={"file": ("xt.pdf", PDF, "application/pdf")},
)
up.raise_for_status()
inv = up.json()["id"]
print("A's invoice:", inv, "\n")

# control: A can see it, otherwise the 404 checks below prove nothing
check(
    "control: A can GET its own invoice",
    requests.get(BASE + "/invoices/" + inv, headers=a).status_code == 200,
)

# B must get 404 on every per-invoice route
tests = [
    ("GET invoice", "get", "/invoices/" + inv, None),
    ("GET file", "get", "/invoices/" + inv + "/file", None),
    ("PATCH invoice", "patch", "/invoices/" + inv, {"supplier_name": "hacked"}),
    ("POST approve", "post", "/invoices/" + inv + "/approve", None),
    ("POST reprocess", "post", "/invoices/" + inv + "/reprocess", None),
]
for name, method, path, body in tests:
    r = requests.request(method, BASE + path, headers=b, json=body)
    check("B gets 404 on " + name, r.status_code == 404, "got %s" % r.status_code)

# reject is a bulk route: it must report the id as skipped, never rejected
r = requests.post(
    BASE + "/invoices/reject",
    headers=b,
    json={"invoice_ids": [inv], "reason": "cross-tenant test"},
)
check("B cannot reject A's invoice", "not found" in r.text, r.text[:200])

# B's list and metrics must not include A's data
ids = [i["id"] for i in requests.get(BASE + "/invoices", headers=b).json()]
check("B's invoice list excludes A's invoice", inv not in ids)
m = requests.get(BASE + "/metrics/corrections", headers=b).json()
check("B's metrics are empty", m.get("invoices_acted_on") == 0, str(m))

# A's invoice must be untouched
after = requests.get(BASE + "/invoices/" + inv, headers=a).json()
check(
    "A's invoice not rejected or edited",
    after["status"] != "rejected" and after.get("supplier_name") != "hacked",
    after["status"],
)

print("\n%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
