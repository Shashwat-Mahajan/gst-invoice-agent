/*
 * Pure helpers for the review desk. No DOM access, no network: loaded by the page as a plain
 * script and by Node for tests (module.exports).
 */
(function (root) {
  "use strict";

  var CH = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";

  var LABELS = {
    supplier_name: "Supplier name",
    supplier_gstin: "Supplier GSTIN",
    invoice_number: "Invoice number",
    invoice_date: "Invoice date",
    payment_terms: "Payment terms",
    subtotal_amount: "Subtotal",
    cgst_amount: "CGST",
    sgst_amount: "SGST",
    igst_amount: "IGST",
    total_amount: "Total",
    line_items: "Line items",
  };
  var TEXT_KEYS = ["supplier_name", "supplier_gstin", "invoice_number", "payment_terms"];
  var MONEY_KEYS = ["subtotal_amount", "cgst_amount", "sgst_amount", "igst_amount", "total_amount"];
  var CORE_KEYS = ["supplier_gstin", "invoice_number", "invoice_date", "total_amount"];
  // below this a field is shown as "low confidence" (a display tier, not the server's review threshold)
  var LOW_CONFIDENCE = 0.9;

  var EDITABLE = { needs_review: true, extracted: true, reviewed: true };
  var REPROCESSABLE = { needs_review: true, uploaded: true, processing: true };

  function status(inv) {
    return String((inv && inv.status) || "").toLowerCase();
  }
  function canEdit(inv) {
    return !!EDITABLE[status(inv)];
  }
  function canReprocess(inv) {
    return !!REPROCESSABLE[status(inv)];
  }

  /* ---- GSTIN checksum (same algorithm as the backend validator) ---- */
  function gstinChecksumValid(g) {
    g = String(g || "").replace(/\s+/g, "").toUpperCase();
    if (!/^[0-9A-Z]{15}$/.test(g)) return false;
    var total = 0;
    for (var i = 0; i < 14; i++) {
      var prod = CH.indexOf(g.charAt(i)) * (i % 2 ? 2 : 1);
      total += Math.floor(prod / 36) + (prod % 36);
    }
    return CH.charAt((36 - (total % 36)) % 36) === g.charAt(14);
  }

  /* ---- money in integer paise, so nothing is ever compared as a float ---- */
  // null = blank, NaN = not a valid amount
  function toCents(v) {
    if (v === null || v === undefined) return null;
    var s = String(v).replace(/[,\s]/g, "").replace(/^(?:rs\.?|inr)/i, "");
    if (s === "") return null;
    var m = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(s);
    if (!m) return NaN;
    var cents = parseInt(m[2], 10) * 100 + parseInt(((m[3] || "") + "00").slice(0, 2), 10);
    return m[1] ? -cents : cents;
  }
  function formatCents(c) {
    var neg = c < 0;
    var a = Math.abs(c);
    var frac = String(a % 100);
    if (frac.length < 2) frac = "0" + frac;
    return (neg ? "-" : "") + Math.floor(a / 100) + "." + frac;
  }
  // canonical decimal string with up to 4 decimals ("959.50" -> "959.5"); null = blank, NaN = invalid
  function normDecimal(v) {
    if (v === null || v === undefined) return null;
    var s = String(v).replace(/[,\s]/g, "");
    if (s === "") return null;
    var m = /^(\d+)(?:\.(\d{1,4}))?$/.exec(s);
    if (!m) return NaN;
    var frac = (m[2] || "").replace(/0+$/, "");
    return String(parseInt(m[1], 10)) + (frac ? "." + frac : "");
  }

  /* ---- do subtotal + taxes add up to the total? (informational, the server re-checks) ---- */
  function totalsCheck(v) {
    var sub = toCents(v.subtotal_amount);
    var tot = toCents(v.total_amount);
    var parts = [v.cgst_amount, v.sgst_amount, v.igst_amount].map(toCents);
    var all = [sub, tot].concat(parts);
    for (var i = 0; i < all.length; i++) if (typeof all[i] === "number" && isNaN(all[i])) return { state: "invalid" };
    if (sub === null || tot === null) return { state: "unknown" };
    var expected = sub;
    parts.forEach(function (c) {
      expected += c || 0;
    });
    var diff = tot - expected;
    var st = diff === 0 ? "ok" : Math.abs(diff) <= 100 ? "rounding" : "mismatch";
    return { state: st, expected: expected, total: tot, diff: diff };
  }

  /* ---- why is this invoice in the queue? ---- */
  function reasonsFor(inv) {
    var reasons = [];
    var flagged = {};
    function add(kind, text, fields) {
      reasons.push({ kind: kind, text: text });
      (fields || []).forEach(function (f) {
        flagged[f] = true;
      });
    }

    var dup = String(inv.duplicate_status || "").toLowerCase();
    if (dup === "exact") add("duplicate", "Exact duplicate of another invoice (same supplier, number and total)");
    else if (dup === "near") add("duplicate", "Possible duplicate of another invoice");

    if (String(inv.gstin_checksum_valid || "").toLowerCase() === "invalid")
      add("gstin", "Supplier GSTIN fails its checksum", ["supplier_gstin"]);
    if (String(inv.totals_reconciled || "").toLowerCase() === "invalid")
      add("totals", "Subtotal plus taxes does not equal the total", MONEY_KEYS);

    var missing = [];
    CORE_KEYS.forEach(function (k) {
      var v = inv[k];
      if (v === null || v === undefined || v === "") {
        missing.push(LABELS[k]);
        flagged[k] = true;
      }
    });
    if (missing.length) reasons.push({ kind: "missing", text: "Missing: " + missing.join(", ") });

    var conf = inv.field_confidence || {};
    Object.keys(conf)
      .sort()
      .forEach(function (k) {
        var c = conf[k];
        if (typeof c === "number" && c < LOW_CONFIDENCE) {
          reasons.push({ kind: "confidence", text: "Low confidence: " + (LABELS[k] || k) + " (" + Math.round(c * 100) + "%)" });
          flagged[k] = true;
        }
      });

    if (!reasons.length && status(inv) === "needs_review")
      reasons.push({
        kind: "other",
        text: "Sent to review during extraction (for example a failed model pass); no single field is flagged",
      });
    return { reasons: reasons, flagged: flagged };
  }

  /* ---- what did the reviewer change? builds the PATCH body (changed fields only) ---- */
  function normText(v) {
    var s = v === null || v === undefined ? "" : String(v).trim();
    return s === "" ? null : s;
  }
  function isBlankRow(r) {
    return ["description", "hsn_code", "quantity", "unit_price", "amount"].every(function (k) {
      return normText(r[k]) === null;
    });
  }

  function diffCorrection(orig, edited) {
    var patch = {};
    var errors = [];

    TEXT_KEYS.forEach(function (k) {
      var a = normText(orig[k]);
      var b = normText(edited[k]);
      if (k === "supplier_gstin" && b) b = b.replace(/\s+/g, "").toUpperCase();
      if (a !== b) patch[k] = b;
    });

    var da = normText(orig.invoice_date);
    var db = normText(edited.invoice_date);
    if (db && !/^\d{4}-\d{2}-\d{2}$/.test(db)) errors.push("Invoice date must be a date (YYYY-MM-DD)");
    else if (da !== db) patch.invoice_date = db;

    MONEY_KEYS.forEach(function (k) {
      var ea = toCents(orig[k]);
      var eb = toCents(edited[k]);
      if (typeof eb === "number" && isNaN(eb)) {
        errors.push(LABELS[k] + " is not a valid amount (use digits and up to two decimals)");
        return;
      }
      if (ea !== eb) patch[k] = eb === null ? null : formatCents(eb);
    });

    var items = [];
    var lineBad = false;
    (edited.line_items || []).forEach(function (r) {
      if (isBlankRow(r)) return;
      var n = items.length + 1;
      var desc = normText(r.description);
      if (!desc) {
        errors.push("Line " + n + " needs a description");
        lineBad = true;
      }
      var qty = normText(r.quantity);
      var q = qty === null ? null : Number(qty);
      if (q !== null && (!isFinite(q) || q < 0)) {
        errors.push("Line " + n + ": quantity is not a valid number");
        lineBad = true;
      }
      var up = normDecimal(r.unit_price);
      var am = normDecimal(r.amount);
      if (typeof up === "number" && isNaN(up)) {
        errors.push("Line " + n + ": rate is not a valid amount");
        lineBad = true;
      }
      if (typeof am === "number" && isNaN(am)) {
        errors.push("Line " + n + ": amount is not a valid amount");
        lineBad = true;
      }
      items.push({ description: desc, hsn_code: normText(r.hsn_code), quantity: q, unit_price: up, amount: am });
    });
    if (!lineBad) {
      var origItems = (orig.line_items || []).map(function (it) {
        return {
          description: normText(it.description),
          hsn_code: normText(it.hsn_code),
          quantity: it.quantity === null || it.quantity === undefined ? null : Number(it.quantity),
          unit_price: normDecimal(it.unit_price),
          amount: normDecimal(it.amount),
        };
      });
      if (JSON.stringify(origItems) !== JSON.stringify(items)) patch.line_items = items;
    }
    return { patch: patch, errors: errors };
  }

  var api = {
    LABELS: LABELS,
    TEXT_KEYS: TEXT_KEYS,
    MONEY_KEYS: MONEY_KEYS,
    status: status,
    canEdit: canEdit,
    canReprocess: canReprocess,
    gstinChecksumValid: gstinChecksumValid,
    toCents: toCents,
    formatCents: formatCents,
    normDecimal: normDecimal,
    totalsCheck: totalsCheck,
    reasonsFor: reasonsFor,
    diffCorrection: diffCorrection,
  };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.DeskLib = api;
})(typeof window !== "undefined" ? window : this);