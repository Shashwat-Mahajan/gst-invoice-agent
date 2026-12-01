const test = require("node:test");
const assert = require("node:assert/strict");
const L = require("../lib.js");

test("status and permissions", () => {
  assert.equal(L.status({ status: "NEEDS_REVIEW" }), "needs_review");
  assert.equal(L.canEdit({ status: "needs_review" }), true);
  assert.equal(L.canEdit({ status: "approved" }), false);
  assert.equal(L.canReprocess({ status: "needs_review" }), true);
  assert.equal(L.canReprocess({ status: "extracted" }), false);
});

test("GSTIN checksum", () => {
  assert.equal(L.gstinChecksumValid("07KEHFN2600Y1Z5"), true);
  assert.equal(L.gstinChecksumValid("07kehfn2600y1z5"), true);
  assert.equal(L.gstinChecksumValid(" 07KEHFN2600Y1Z5 "), true);
  assert.equal(L.gstinChecksumValid("07KEHFN2600Y1Z6"), false);
  assert.equal(L.gstinChecksumValid("07KEHFN"), false);
  assert.equal(L.gstinChecksumValid(""), false);
});

test("money in paise", () => {
  assert.equal(L.toCents("1,234.50"), 123450);
  assert.equal(L.toCents("Rs. 95,317.36"), 9531736);
  assert.equal(L.toCents("-5"), -500);
  assert.equal(L.toCents(""), null);
  assert.equal(L.toCents(null), null);
  assert.ok(Number.isNaN(L.toCents("abc")));
  assert.ok(Number.isNaN(L.toCents("12.345")));
  assert.equal(L.formatCents(9531736), "95317.36");
  assert.equal(L.formatCents(5), "0.05");
  assert.equal(L.formatCents(-250), "-2.50");
  assert.equal(L.normDecimal("959.50"), "959.5");
  assert.equal(L.normDecimal("1,000"), "1000");
  assert.equal(L.normDecimal(""), null);
  assert.ok(Number.isNaN(L.normDecimal("x")));
});

test("totals check", () => {
  const base = {
    subtotal_amount: "85104.78",
    cgst_amount: "5106.29",
    sgst_amount: "5106.29",
  };
  assert.equal(
    L.totalsCheck({ ...base, total_amount: "95317.36" }).state,
    "ok",
  );
  assert.equal(
    L.totalsCheck({ ...base, total_amount: "95317.90" }).state,
    "rounding",
  );
  assert.equal(
    L.totalsCheck({ ...base, total_amount: "95400.00" }).state,
    "mismatch",
  );
  assert.equal(L.totalsCheck({ total_amount: "100" }).state, "unknown");
  assert.equal(
    L.totalsCheck({ ...base, subtotal_amount: "abc", total_amount: "1" }).state,
    "invalid",
  );
});

test("reasons for review", () => {
  const full = {
    status: "needs_review",
    supplier_gstin: "07KEHFN2600Y1Z5",
    invoice_number: "A1",
    invoice_date: "2026-05-18",
    total_amount: "10.00",
  };
  const bad = L.reasonsFor({ ...full, gstin_checksum_valid: "invalid" });
  assert.ok(bad.reasons.some((r) => r.kind === "gstin"));
  assert.equal(bad.flagged.supplier_gstin, true);

  const dup = L.reasonsFor({ ...full, duplicate_status: "exact" });
  assert.ok(dup.reasons.some((r) => r.kind === "duplicate"));

  const missing = L.reasonsFor({ status: "needs_review" });
  assert.ok(missing.reasons.some((r) => r.kind === "missing"));

  const low = L.reasonsFor({
    ...full,
    field_confidence: { invoice_date: 0.5 },
  });
  assert.ok(low.reasons.some((r) => r.kind === "confidence"));
  assert.equal(low.flagged.invoice_date, true);

  const other = L.reasonsFor(full);
  assert.deepEqual(
    other.reasons.map((r) => r.kind),
    ["other"],
  );
});

const orig = {
  supplier_name: "Raj Industries",
  supplier_gstin: "07KEHFN2600Y1Z5",
  invoice_number: "A1",
  payment_terms: null,
  invoice_date: "2026-05-18",
  total_amount: "95317.36",
  line_items: [
    {
      description: "Tape",
      hsn_code: "3919",
      quantity: 32,
      unit_price: "85.56",
      amount: "2737.92",
    },
  ],
};
const same = () => ({
  supplier_name: "Raj Industries ",
  supplier_gstin: "07KEHFN2600Y1Z5",
  invoice_number: "A1",
  payment_terms: "",
  invoice_date: "2026-05-18",
  total_amount: "95,317.36",
  line_items: [
    {
      description: "Tape",
      hsn_code: "3919",
      quantity: "32",
      unit_price: "85.56",
      amount: "2737.92",
    },
  ],
});

test("correction diff sends only real changes", () => {
  const d = L.diffCorrection(orig, same());
  assert.deepEqual(d.patch, {});
  assert.deepEqual(d.errors, []);
});

test("correction diff: text, GSTIN normalizing, money", () => {
  const e = same();
  e.invoice_number = "A2";
  e.supplier_gstin = " 07kehfn2600y1z6 ";
  e.total_amount = "95,400";
  const d = L.diffCorrection(orig, e);
  assert.equal(d.patch.invoice_number, "A2");
  assert.equal(d.patch.supplier_gstin, "07KEHFN2600Y1Z6");
  assert.equal(d.patch.total_amount, "95400.00");
  assert.equal(d.patch.supplier_name, undefined);
});

test("correction diff: validation errors", () => {
  let e = same();
  e.invoice_date = "18/05/2026";
  assert.equal(L.diffCorrection(orig, e).errors.length, 1);
  e = same();
  e.total_amount = "abc";
  assert.equal(L.diffCorrection(orig, e).errors.length, 1);
  e = same();
  e.line_items.push({
    description: "",
    hsn_code: "",
    quantity: "2",
    unit_price: "",
    amount: "",
  });
  assert.equal(L.diffCorrection(orig, e).errors.length, 1);
});

test("correction diff: line items", () => {
  let e = same();
  e.line_items[0].amount = "2737.93";
  assert.ok(Array.isArray(L.diffCorrection(orig, e).patch.line_items));
  e = same();
  e.line_items.push({
    description: "",
    hsn_code: "",
    quantity: "",
    unit_price: "",
    amount: "",
  });
  assert.deepEqual(L.diffCorrection(orig, e).patch, {});
});
