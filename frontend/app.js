/*
 * Review desk. One page, no framework, no build step; served by the API at /ui.
 *
 * Every value shown here (supplier names, invoice numbers, line items) comes from an untrusted document,
 * so the page builds its DOM with createElement/textContent and never uses innerHTML.
 */
(function () {
  "use strict";

  var Lib = window.DeskLib;

  var TABS = [
    { key: "needs_review", label: "Needs review", statuses: ["needs_review"] },
    { key: "extracted", label: "Extracted", statuses: ["extracted"] },
    { key: "reviewed", label: "Reviewed", statuses: ["reviewed"] },
    { key: "approved", label: "Approved", statuses: ["approved"] },
    { key: "rejected", label: "Rejected", statuses: ["rejected"] },
    { key: "exported", label: "Exported", statuses: ["exported"] },
    {
      key: "processing",
      label: "Processing",
      statuses: ["uploaded", "processing"],
    },
    { key: "all", label: "All", statuses: null },
  ];
  var TEXT_FIELDS = ["supplier_name", "supplier_gstin", "invoice_number"];
  var MONEY_FIELDS = [
    "subtotal_amount",
    "cgst_amount",
    "sgst_amount",
    "igst_amount",
    "total_amount",
  ];
  var LINE_COLUMNS = [
    ["description", "Description"],
    ["hsn_code", "HSN"],
    ["quantity", "Qty"],
    ["unit_price", "Rate"],
    ["amount", "Amount"],
  ];

  var state = {
    token: null,
    invoices: [],
    filter: "needs_review",
    search: "",
    selectedId: null,
    docFor: null,
    docUrl: null,
    docSeq: 0,
    form: null,
    pollTimer: null,
    pending: {},
    counts: {},
    hasMore: false,
    offset: 0,
    uploading: false,
    busy: false,
    bannerTimer: null,
  };
  try {
    state.token = sessionStorage.getItem("desk_token");
  } catch (e) {
    state.token = null;
  }

  function $(id) {
    return document.getElementById(id);
  }
  function el(tag, props, kids) {
    var n = document.createElement(tag);
    props = props || {};
    Object.keys(props).forEach(function (k) {
      var v = props[k];
      if (v === null || v === undefined || v === false) return;
      if (k === "class") n.className = v;
      else if (k === "text") n.textContent = v;
      else if (k === "on")
        Object.keys(v).forEach(function (ev) {
          n.addEventListener(ev, v[ev]);
        });
      else if (k === "value") n.value = v;
      else n.setAttribute(k, v === true ? "" : v);
    });
    (kids || []).forEach(function (c) {
      if (c)
        n.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
    });
    return n;
  }
  function clear(n) {
    while (n.firstChild) n.removeChild(n.firstChild);
  }

  /* ---------------------------------------------------------------- network */
  function errorText(status, data) {
    if (data && typeof data.detail === "string") return data.detail;
    if (data && Array.isArray(data.detail))
      return data.detail
        .map(function (d) {
          var where = Array.isArray(d.loc)
            ? d.loc
                .filter(function (x) {
                  return x !== "body";
                })
                .join(".")
            : "";
          return (where ? where + ": " : "") + (d.msg || "invalid");
        })
        .join("; ");
    return "Request failed (" + status + ")";
  }

  function api(path, opts) {
    opts = opts || {};
    var headers = opts.headers || {};
    if (state.token) headers["Authorization"] = "Bearer " + state.token;
    return fetch(path, {
      method: opts.method || "GET",
      headers: headers,
      body: opts.body,
    }).then(function (res) {
      if (res.status === 401 && !opts.noRedirect) {
        logout("Your session ended. Please sign in again.");
        throw new Error("Not signed in");
      }
      if (opts.blob && res.ok) return res.blob();
      return res.text().then(function (txt) {
        var data = null;
        try {
          data = txt ? JSON.parse(txt) : null;
        } catch (e) {
          data = null;
        }
        if (!res.ok) throw new Error(errorText(res.status, data));
        return data;
      });
    });
  }
  function sendJson(path, method, obj) {
    return api(path, {
      method: method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(obj),
    });
  }

  /* ---------------------------------------------------------------- messages */
  function flash(text, kind) {
    var b = $("banner");
    b.textContent = text;
    b.className = "banner" + (kind ? " " + kind : "");
    b.hidden = false;
    clearTimeout(state.bannerTimer);
    state.bannerTimer = setTimeout(function () {
      b.hidden = true;
    }, 7000);
  }

  /* ---------------------------------------------------------------- session */
  function showLogin(message) {
    $("desk-view").hidden = true;
    $("login-view").hidden = false;
    var err = $("login-error");
    err.hidden = !message;
    err.textContent = message || "";
  }
  function showDesk() {
    $("login-view").hidden = true;
    $("desk-view").hidden = false;
  }
  function logout(message) {
    stopWatch();
    releaseDoc();
    state.token = null;
    state.invoices = [];
    state.selectedId = null;
    state.docFor = null;
    state.form = null;
    try {
      sessionStorage.removeItem("desk_token");
    } catch (e) {
      /* ignore */
    }
    $("detail").hidden = true;
    showLogin(message);
  }

  function login(email, password) {
    var body = new URLSearchParams();
    body.set("username", email);
    body.set("password", password);
    return api("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded" },
      body: body.toString(),
      noRedirect: true,
    }).then(function (data) {
      state.token = data.access_token;
      try {
        sessionStorage.setItem("desk_token", state.token);
      } catch (e) {
        /* ignore */
      }
    });
  }

  /* ---------------------------------------------------------------- data */
    var PAGE = 100;
    function tabQuery(offset) {
      var tab = tabFor(state.filter);
      var q = "/invoices?limit=" + PAGE + "&offset=" + offset;
      if (tab.statuses) q += "&status=" + tab.statuses.join(",");
      return q;
    }
    function refreshCounts() {
      return api("/invoices/counts")
        .then(function (c) {
          state.counts = c || {};
          renderTabs();
        })
        .catch(function () {});
    }
    function loadMore() {
      return api(tabQuery(state.offset)).then(function (list) {
        list = list || [];
        list.forEach(function (inv) {
          if (!byId(inv.id)) state.invoices.push(inv);
        });
        state.offset += list.length;
        state.hasMore = list.length === PAGE;
        renderList();
      });
    }
    function loadInvoices() {
      return Promise.all([api("/invoices/counts"), api(tabQuery(0))]).then(
        function (r) {
          state.counts = r[0] || {};
          state.invoices = r[1] || [];
          state.offset = state.invoices.length;
          state.hasMore = state.invoices.length === PAGE;
          renderTabs();
          var vis = visibleInvoices();
          if (!selected() || vis.indexOf(selected()) === -1) {
            state.selectedId = vis.length ? vis[0].id : null;
            state.docFor = null;
          }
          renderList();
          renderDetail();
        },
      );
    }
  function selected() {
    for (var i = 0; i < state.invoices.length; i++)
      if (state.invoices[i].id === state.selectedId) return state.invoices[i];
    return null;
  }
  function byId(id) {
    for (var i = 0; i < state.invoices.length; i++)
      if (state.invoices[i].id === id) return state.invoices[i];
    return null;
  }
  function replaceInvoice(inv) {
    var found = false;
    for (var i = 0; i < state.invoices.length; i++)
      if (state.invoices[i].id === inv.id) {
        state.invoices[i] = inv;
        found = true;
      }
        if (!found) state.invoices.push(inv);
        refreshCounts();
        renderTabs();
        renderList();
    if (inv.id === state.selectedId) renderDetail();
  }
  function tabFor(key) {
    for (var i = 0; i < TABS.length; i++)
      if (TABS[i].key === key) return TABS[i];
    return TABS[0];
  }
  function visibleInvoices() {
    var tab = tabFor(state.filter);
    var q = state.search.trim().toLowerCase();
    var out = state.invoices.filter(function (inv) {
      if (tab.statuses && tab.statuses.indexOf(Lib.status(inv)) === -1)
        return false;
      if (!q) return true;
      return [
        inv.original_filename,
        inv.supplier_name,
        inv.invoice_number,
        inv.supplier_gstin,
      ].some(function (v) {
        return (
          String(v || "")
            .toLowerCase()
            .indexOf(q) !== -1
        );
      });
    });
    var oldestFirst = state.filter === "needs_review";
    out.sort(function (a, b) {
      var x = String(a.created_at || "");
      var y = String(b.created_at || "");
      return oldestFirst
        ? x < y
          ? -1
          : x > y
            ? 1
            : 0
        : x < y
          ? 1
          : x > y
            ? -1
            : 0;
    });
    return out;
  }
  function neighbourId(id) {
    var vis = visibleInvoices();
    for (var i = 0; i < vis.length; i++)
      if (vis[i].id === id) return (vis[i + 1] || vis[i - 1] || {}).id || null;
    return null;
  }

  /* ---------------------------------------------------------------- list */
  function title(inv) {
    return inv.supplier_name || inv.original_filename || inv.id;
  }
    function showTab(key) {
      state.filter = key;
      state.selectedId = null;
      state.docFor = null;
      return loadInvoices().catch(function (e) {
        flash(e.message, "err");
      });
    }
  function renderTabs() {
    var box = $("tabs");
    clear(box);
    TABS.forEach(function (t) {
            var n = 0;
            Object.keys(state.counts).forEach(function (s) {
              if (!t.statuses || t.statuses.indexOf(s) !== -1)
                n += state.counts[s];
            });
      box.appendChild(
        el("button", {
          type: "button",
          class: "tab" + (state.filter === t.key ? " on" : ""),
          text: t.label + " " + n,
          "data-tab": t.key,
          on: {
            click: function () {
              if (!confirmDiscard()) return;
              showTab(t.key);
            },
          },
        }),
      );
    });
  }
  function renderList() {
    var ul = $("list");
    clear(ul);
    var vis = visibleInvoices();
    if (!vis.length)
      ul.appendChild(el("li", { class: "muted pad", text: "Nothing here." }));
    vis.forEach(function (inv) {
      var info = Lib.reasonsFor(inv);
      var kinds = {};
      info.reasons.forEach(function (r) {
        kinds[r.kind] = true;
      });
      var tags = [];
      if (kinds.duplicate)
        tags.push(el("span", { class: "tag duplicate", text: "Duplicate" }));
      if (kinds.gstin) tags.push(el("span", { class: "tag", text: "GSTIN" }));
      if (kinds.totals) tags.push(el("span", { class: "tag", text: "Totals" }));
      if (kinds.missing)
        tags.push(el("span", { class: "tag", text: "Missing" }));
      if (kinds.confidence)
        tags.push(el("span", { class: "tag", text: "Low confidence" }));
      if (kinds.other) tags.push(el("span", { class: "tag", text: "Flagged" }));
      var sub = [inv.invoice_number, inv.total_amount]
        .filter(Boolean)
        .join("  \u00b7  ");
      ul.appendChild(
        el(
          "li",
          {
            class: "item" + (inv.id === state.selectedId ? " on" : ""),
            "data-id": inv.id,
            on: {
              click: function () {
                selectInvoice(inv.id);
              },
            },
          },
          [
            el("div", { class: "top", text: title(inv) }),
            el("div", {
              class: "sub",
              text: sub || inv.original_filename || "",
            }),
            tags.length ? el("div", { class: "tags" }, tags) : null,
          ],
        ),
      );
    });
    if (state.hasMore)
      ul.appendChild(
        el("li", { class: "pad" }, [
          el("button", {
            type: "button",
            text: "Load more",
            on: {
              click: function () {
                loadMore().catch(function (e) {
                  flash(e.message, "err");
                });
              },
            },
          }),
        ]),
      );
  }

  /* ---------------------------------------------------------------- selection */
  function isDirty() {
    var inv = selected();
    if (!inv || !state.form || !Lib.canEdit(inv)) return false;
    var d = Lib.diffCorrection(inv, readForm());
    return Object.keys(d.patch).length > 0;
  }
  function confirmDiscard() {
    if (!isDirty()) return true;
    return window.confirm(
      "You have unsaved changes on this invoice. Discard them?",
    );
  }
  function selectInvoice(id) {
    if (id === state.selectedId) return;
    if (!confirmDiscard()) return;
    state.selectedId = id;
    renderList();
    renderDetail();
  }
  function selectAfter(nextId) {
    var vis = visibleInvoices();
    var pick =
      nextId && byId(nextId) && vis.indexOf(byId(nextId)) !== -1
        ? nextId
        : vis.length
          ? vis[0].id
          : null;
    state.selectedId = pick;
    state.docFor = null;
    renderList();
    renderDetail();
  }

  /* ---------------------------------------------------------------- detail */
  function renderDetail() {
    var inv = selected();
    $("empty").hidden = !!inv;
    $("detail").hidden = !inv;
    if (!inv) {
      releaseDoc();
      state.form = null;
      return;
    }
    $("detail-title").textContent = title(inv);
    var pill = $("detail-status");
    pill.textContent = Lib.status(inv).replace("_", " ");
    pill.className = "pill " + Lib.status(inv);

    var info = Lib.reasonsFor(inv);
    renderReasons(info.reasons);
    renderDuplicate(inv);
    buildForm(inv, info.flagged);
    refreshControls();
    if (state.docFor !== inv.id) loadDocument(inv);
  }

  function renderReasons(reasons) {
    var box = $("reasons");
    clear(box);
    if (!reasons.length) return;
    box.appendChild(
      el("div", { class: "reasons" }, [
        el("strong", { text: "Why this needs a look" }),
        el(
          "ul",
          {},
          reasons.map(function (r) {
            return el("li", { text: r.text });
          }),
        ),
      ]),
    );
  }

  function renderDuplicate(inv) {
    var box = $("dup-banner");
    clear(box);
    var dup = String(inv.duplicate_status || "").toLowerCase();
    if ((dup !== "exact" && dup !== "near") || !inv.duplicate_of_invoice_id) {
      box.hidden = true;
      return;
    }
    var other = byId(inv.duplicate_of_invoice_id);
    var text = other
      ? "Looks like a duplicate of: " +
        [title(other), other.invoice_number, other.total_amount]
          .filter(Boolean)
          .join(", ")
      : "Looks like a duplicate of another invoice (" +
        inv.duplicate_of_invoice_id +
        ")";
    box.appendChild(el("span", { text: text }));
    if (other)
      box.appendChild(
        el("button", {
          type: "button",
          text: "Open that invoice",
          on: {
            click: function () {
              selectInvoice(other.id);
            },
          },
        }),
      );
    box.hidden = false;
  }

  function fieldRow(inv, key, flagged, input, hintNode) {
    var conf = (inv.field_confidence || {})[key];
    var confNode =
      typeof conf === "number"
        ? el("span", {
            class: "conf" + (conf < 0.9 ? " low" : ""),
            text: Math.round(conf * 100) + "% confident",
          })
        : el("span", { class: "conf", text: "" });
    return el(
      "div",
      { class: "field" + (flagged[key] ? " flagged" : ""), "data-field": key },
      [
        el("div", { class: "head" }, [
          el("span", { text: Lib.LABELS[key] }),
          confNode,
        ]),
        input,
        hintNode || null,
      ],
    );
  }

  function buildForm(inv, flagged) {
    var editable = Lib.canEdit(inv);
    var box = $("fields");
    clear(box);
    var form = { inputs: {}, hints: {}, lines: [], body: null };
    state.form = form;

    function textInput(key, type) {
      var v = inv[key];
      var input = el("input", {
        type: type || "text",
        value: v === null || v === undefined ? "" : String(v),
        disabled: !editable,
        "data-key": key,
        autocomplete: "off",
        on: { input: onEdit },
      });
      form.inputs[key] = input;
      return input;
    }
    function addField(key, type, withHint) {
      var hint = null;
      if (withHint) {
        hint = el("div", { class: "hint" });
        form.hints[key] = hint;
      }
      box.appendChild(fieldRow(inv, key, flagged, textInput(key, type), hint));
    }

    TEXT_FIELDS.forEach(function (k) {
      addField(k, "text", k === "supplier_gstin");
    });
    addField("invoice_date", "date", false);
    addField("payment_terms", "text", false);
    MONEY_FIELDS.forEach(function (k) {
      addField(k, "text", k === "total_amount");
    });

    // line items
    var tbody = el("tbody");
    form.body = tbody;
    var head = el(
      "tr",
      {},
      LINE_COLUMNS.map(function (c) {
        return el("th", { text: c[1] });
      }).concat([el("th")]),
    );
    var table = el("table", { class: "lines" }, [
      el("thead", {}, [head]),
      tbody,
    ]);
    box.appendChild(
      el(
        "div",
        {
          class: "field" + (flagged.line_items ? " flagged" : ""),
          "data-field": "line_items",
        },
        [
          el("div", { class: "head" }, [
            el("span", { text: Lib.LABELS.line_items }),
            el("span", {
              class:
                "conf" +
                (typeof (inv.field_confidence || {}).line_items === "number" &&
                inv.field_confidence.line_items < 0.9
                  ? " low"
                  : ""),
              text:
                typeof (inv.field_confidence || {}).line_items === "number"
                  ? Math.round(inv.field_confidence.line_items * 100) +
                    "% confident"
                  : "",
            }),
          ]),
          table,
          editable
            ? el("button", {
                type: "button",
                id: "add-line",
                text: "Add line",
                on: {
                  click: function () {
                    addLineRow({});
                    onEdit();
                  },
                },
              })
            : null,
        ],
      ),
    );
    (inv.line_items || []).forEach(addLineRow);

    function addLineRow(item) {
      var row = { inputs: {} };
      var tr = el("tr");
      LINE_COLUMNS.forEach(function (c) {
        var v = item[c[0]];
        var input = el("input", {
          type: "text",
          value: v === null || v === undefined ? "" : String(v),
          disabled: !editable,
          "aria-label": c[1],
          on: { input: onEdit },
        });
        row.inputs[c[0]] = input;
        tr.appendChild(el("td", {}, [input]));
      });
      tr.appendChild(
        el("td", {}, [
          editable
            ? el("button", {
                type: "button",
                text: "\u00d7",
                title: "Remove line",
                on: {
                  click: function () {
                    tr.parentNode.removeChild(tr);
                    form.lines.splice(form.lines.indexOf(row), 1);
                    onEdit();
                  },
                },
              })
            : null,
        ]),
      );
      form.body.appendChild(tr);
      form.lines.push(row);
    }
    updateLiveChecks();
  }

  function readForm() {
    var out = {};
    var f = state.form;
    Object.keys(f.inputs).forEach(function (k) {
      out[k] = f.inputs[k].value;
    });
    out.line_items = f.lines.map(function (r) {
      var o = {};
      LINE_COLUMNS.forEach(function (c) {
        o[c[0]] = r.inputs[c[0]].value;
      });
      return o;
    });
    return out;
  }

  function setHint(node, text, kind) {
    if (!node) return;
    node.textContent = text;
    node.className = "hint" + (kind ? " " + kind : "");
  }
  function updateLiveChecks() {
    var f = state.form;
    if (!f) return;
    var v = readForm();
    var g = String(v.supplier_gstin || "").trim();
    if (!g) setHint(f.hints.supplier_gstin, "", "");
    else if (Lib.gstinChecksumValid(g))
      setHint(f.hints.supplier_gstin, "GSTIN checksum is valid", "ok");
    else
      setHint(
        f.hints.supplier_gstin,
        "GSTIN checksum fails (check for a misread character)",
        "bad",
      );

    var t = Lib.totalsCheck(v);
    if (t.state === "ok")
      setHint(
        f.hints.total_amount,
        "Subtotal plus taxes equals the total",
        "ok",
      );
    else if (t.state === "rounding")
      setHint(
        f.hints.total_amount,
        "Differs from subtotal plus taxes by " +
          Lib.formatCents(Math.abs(t.diff)) +
          " (rounding?)",
        "ok",
      );
    else if (t.state === "mismatch")
      setHint(
        f.hints.total_amount,
        "Subtotal plus taxes is " +
          Lib.formatCents(t.expected) +
          ", the total says " +
          Lib.formatCents(t.total),
        "bad",
      );
    else if (t.state === "invalid")
      setHint(
        f.hints.total_amount,
        "One of the amounts is not a valid number",
        "bad",
      );
    else setHint(f.hints.total_amount, "", "");
  }

  function onEdit() {
    updateLiveChecks();
    refreshControls();
  }

  function refreshControls() {
    var inv = selected();
    var errBox = $("form-errors");
    if (!inv || !state.form) return;
    var editable = Lib.canEdit(inv);
    var d = editable
      ? Lib.diffCorrection(inv, readForm())
      : { patch: {}, errors: [] };
    var changed = Object.keys(d.patch).length > 0;
    errBox.hidden = !d.errors.length;
    errBox.textContent = d.errors.join(". ");
    var lock = state.busy;
    $("btn-save").disabled =
      lock || !editable || !changed || d.errors.length > 0;
    $("btn-approve").disabled = lock || !editable || d.errors.length > 0;
    $("btn-reject").disabled = lock || !editable;
    $("btn-reprocess").disabled = lock || !Lib.canReprocess(inv);
  }
  function setBusy(b) {
    state.busy = b;
    refreshControls();
  }

  /* ---------------------------------------------------------------- document pane */
  function releaseDoc() {
    state.docSeq++;
    if (state.docUrl) {
      try {
        URL.revokeObjectURL(state.docUrl);
      } catch (e) {
        /* ignore */
      }
    }
    state.docUrl = null;
    state.docFor = null;
    var view = $("doc-view");
    if (view) clear(view);
    var open = $("doc-open");
    if (open) {
      open.hidden = true;
      open.removeAttribute("href");
    }
  }
  function loadDocument(inv) {
    releaseDoc();
    var seq = state.docSeq;
    state.docFor = inv.id;
    var view = $("doc-view");
    view.appendChild(el("p", { class: "muted pad", text: "Loading document" }));
    api("/invoices/" + encodeURIComponent(inv.id) + "/file", { blob: true })
      .then(function (blob) {
        if (seq !== state.docSeq) return;
        state.docUrl = URL.createObjectURL(blob);
        clear(view);
        var type = String(blob.type || "").toLowerCase();
        if (type === "application/pdf")
          view.appendChild(
            el("iframe", { src: state.docUrl, title: "Invoice document" }),
          );
        else if (type === "image/png" || type === "image/jpeg")
          view.appendChild(
            el("img", { src: state.docUrl, alt: "Invoice document" }),
          );
        else
          view.appendChild(
            el("p", {
              class: "muted pad",
              text: "This file type cannot be previewed.",
            }),
          );
        var open = $("doc-open");
        open.href = state.docUrl;
        open.hidden = false;
      })
      .catch(function (e) {
        if (seq !== state.docSeq) return;
        clear(view);
        view.appendChild(
          el("p", {
            class: "errors pad",
            text: "Could not load the document: " + e.message,
          }),
        );
      });
  }

  /* ---------------------------------------------------------------- actions */
  function run(fn) {
    if (state.busy) return Promise.resolve();
    setBusy(true);
    return Promise.resolve()
      .then(fn)
      .catch(function (e) {
        if (e && e.message !== "Not signed in")
          flash(e.message || "Something went wrong", "err");
      })
      .then(function () {
        setBusy(false);
      });
  }

  function saveCurrent() {
    var inv = selected();
    var d = Lib.diffCorrection(inv, readForm());
    if (d.errors.length) return Promise.reject(new Error(d.errors[0]));
    if (!Object.keys(d.patch).length) return Promise.resolve(inv);
    return sendJson(
      "/invoices/" + encodeURIComponent(inv.id),
      "PATCH",
      d.patch,
    ).then(function (updated) {
      replaceInvoice(updated);
      return updated;
    });
  }

  function onSave() {
    return run(function () {
      return saveCurrent().then(function (u) {
        flash("Saved corrections for " + title(u), "ok");
      });
    });
  }

  function onApprove() {
    var inv = selected();
    if (!inv) return Promise.resolve();
    var next = neighbourId(inv.id);
    return run(function () {
      return saveCurrent()
        .then(function () {
          return api("/invoices/" + encodeURIComponent(inv.id) + "/approve", {
            method: "POST",
          });
        })
        .then(function (done) {
          replaceInvoice(done);
          flash("Approved " + title(done), "ok");
          selectAfter(next);
        });
    });
  }

  function openReject() {
    if (!selected()) return;
    $("reject-reason").value = "";
    $("reject-error").hidden = true;
    $("reject-overlay").hidden = false;
    $("reject-reason").focus();
  }
  function closeReject() {
    $("reject-overlay").hidden = true;
  }
  function onRejectSubmit(ev) {
    ev.preventDefault();
    var inv = selected();
    var reason = $("reject-reason").value.trim();
    if (!inv) return closeReject();
    if (!reason) {
      $("reject-error").textContent = "Please give a reason.";
      $("reject-error").hidden = false;
      return;
    }
    var next = neighbourId(inv.id);
    closeReject();
    return run(function () {
      return sendJson("/invoices/reject", "POST", {
        invoice_ids: [inv.id],
        reason: reason,
      })
        .then(function (res) {
          if (res.rejected && res.rejected.indexOf(inv.id) !== -1)
            return api("/invoices/" + encodeURIComponent(inv.id));
          var why =
            (res.skipped && res.skipped[0] && res.skipped[0].why) ||
            "the server did not reject it";
          throw new Error("Not rejected: " + why);
        })
        .then(function (updated) {
          replaceInvoice(updated);
          flash("Rejected " + title(updated), "ok");
          selectAfter(next);
        });
    });
  }

  function onReprocess() {
    var inv = selected();
    if (!inv) return Promise.resolve();
    if (!confirmDiscard()) return Promise.resolve();
    return run(function () {
      return api("/invoices/" + encodeURIComponent(inv.id) + "/reprocess", {
        method: "POST",
      }).then(function (res) {
        if (res.requeued && res.requeued.indexOf(inv.id) !== -1) {
          flash(
            "Queued for reprocessing. This page updates when extraction finishes.",
            "ok",
          );
          return api("/invoices/" + encodeURIComponent(inv.id)).then(
            function (u) {
              replaceInvoice(u);
              watchInvoices([inv.id]);
            },
          );
        }
        var why =
          (res.skipped && res.skipped[0] && res.skipped[0].why) ||
          "the server did not queue it";
        throw new Error("Not reprocessed: " + why);
      });
    });
  }

  /* ---------------------------------------------------------------- upload */
  function onUploadFiles(fileList) {
    var files = Array.prototype.slice.call(fileList || []);
    if (!files.length || state.uploading) return Promise.resolve();
    state.uploading = true;
    var btn = $("upload-btn");
    btn.disabled = true;
    var ok = [];
    var failed = [];
    var chain = Promise.resolve();
    files.forEach(function (f, i) {
      chain = chain.then(function () {
        btn.textContent =
          "Uploading " + (i + 1) + " of " + files.length + "\u2026";
        var body = new FormData();
        body.append("file", f);
        return api("/invoices/upload", { method: "POST", body: body }).then(
          function (res) {
            ok.push(res.id);
          },
          function (e) {
            if (e && e.message === "Not signed in") throw e;
            failed.push(f.name + ": " + (e && e.message));
          },
        );
      });
    });
    return chain
      .then(function () {
        return Promise.all(
          ok.map(function (id) {
            return api("/invoices/" + encodeURIComponent(id)).then(
              replaceInvoice,
            );
          }),
        );
      })
      .then(function () {
        if (ok.length) {
          watchInvoices(ok);
          if (!isDirty()) showTab("processing");
        }
        var msg = ok.length
          ? "Uploaded " +
            ok.length +
            (ok.length === 1 ? " invoice" : " invoices") +
            ". Extraction runs in the background."
          : "";
        if (failed.length)
          msg +=
            (msg ? " " : "") +
            failed.length +
            " failed: " +
            failed.slice(0, 2).join("; ");
        flash(msg || "Nothing was uploaded", failed.length ? "err" : "ok");
      })
      .catch(function (e) {
        if (e && e.message !== "Not signed in")
          flash(e.message || "Upload failed", "err");
      })
      .then(function () {
        state.uploading = false;
        btn.disabled = false;
        btn.textContent = "Upload invoices";
        $("upload-input").value = "";
      });
  }

  /* ---------------------------------------------------------------- watching extraction */
  function stopWatch() {
    if (state.pollTimer) clearInterval(state.pollTimer);
    state.pollTimer = null;
    state.pending = {};
  }
  function watchInvoices(ids) {
    ids.forEach(function (id) {
      state.pending[id] = 0;
    });
    if (state.pollTimer) return;
    state.pollTimer = setInterval(pollPending, 4000);
  }
  function pollPending() {
    var ids = Object.keys(state.pending);
    if (!ids.length) {
      stopWatch();
      return;
    }
    ids.forEach(function (id) {
      state.pending[id]++;
      api("/invoices/" + encodeURIComponent(id))
        .then(function (u) {
          if (!(id in state.pending)) return;
          var st = Lib.status(u);
          if (st !== "uploaded" && st !== "processing") {
            delete state.pending[id];
            replaceInvoice(u);
            flash(
              "Extraction finished: " +
                title(u) +
                " is " +
                st.replace("_", " "),
              "ok",
            );
          } else if (state.pending[id] > 75) {
            delete state.pending[id];
          }
        })
        .catch(function () {
          delete state.pending[id];
        });
    });
  }

  /* ---------------------------------------------------------------- wiring */
  $("login-form").addEventListener("submit", function (ev) {
    ev.preventDefault();
    var btn = ev.target.querySelector("button[type=submit]");
    btn.disabled = true;
    login($("login-email").value.trim(), $("login-password").value)
      .then(function () {
        $("login-password").value = "";
        showDesk();
        return loadInvoices();
      })
      .catch(function (e) {
        if (!state.token) showLogin(e.message || "Could not sign in");
        else flash(e.message, "err");
      })
      .then(function () {
        btn.disabled = false;
      });
  });
  $("logout-btn").addEventListener("click", function () {
    if (!confirmDiscard()) return;
    logout("");
  });
  $("refresh-btn").addEventListener("click", function () {
    if (!confirmDiscard()) return;
    state.docFor = null;
    loadInvoices().catch(function (e) {
      flash(e.message, "err");
    });
  });
      $("spot-btn").addEventListener("click", function () {
        if (!confirmDiscard()) return;
        api("/invoices?status=extracted&limit=500")
          .then(function (pool) {
            if (!pool || !pool.length) {
              flash("No extracted invoices waiting for a spot-check", "ok");
              return;
            }
            var pick = pool[Math.floor(Math.random() * pool.length)];
            state.search = "";
            $("search").value = "";
            state.filter = "extracted";
            state.selectedId = pick.id;
            state.docFor = null;
            return loadInvoices().then(function () {
              if (!byId(pick.id)) replaceInvoice(pick);
              state.selectedId = pick.id;
              state.docFor = null;
              renderList();
              renderDetail();
            });
          })
          .catch(function (e) {
            flash(e.message, "err");
          });
      });
  $("upload-btn").addEventListener("click", function () {
    if (!state.uploading) $("upload-input").click();
  });
  $("upload-input").addEventListener("change", function (ev) {
    onUploadFiles(ev.target.files);
  });
  $("search").addEventListener("input", function (ev) {
    state.search = ev.target.value;
    renderList();
  });
  $("btn-save").addEventListener("click", onSave);
  $("btn-approve").addEventListener("click", onApprove);
  $("btn-reject").addEventListener("click", openReject);
  $("btn-reprocess").addEventListener("click", onReprocess);
  $("reject-form").addEventListener("submit", onRejectSubmit);
  $("reject-cancel").addEventListener("click", closeReject);
  window.addEventListener("beforeunload", function (ev) {
    if (isDirty()) {
      ev.preventDefault();
      ev.returnValue = "";
    }
  });

  if (state.token) {
    showDesk();
    loadInvoices().catch(function (e) {
      if (state.token) flash(e.message, "err");
    });
  } else showLogin("");
})();
