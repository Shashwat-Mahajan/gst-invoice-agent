"""
Confidence-gated LLM verification pass (Phase 2). Only fields the
heuristic extractor flagged as low-confidence go through here -- this
keeps API usage minimal (free-tier friendly) rather than re-verifying
every field on every invoice regardless of how confident PaddleOCR/regex
already were.

The model looks at the actual invoice image (not just OCR'd text) and
either confirms or corrects each requested field. Where it disagrees
with the heuristic value, that disagreement itself is useful signal --
it's surfaced in the result so the human reviewer can see both.

line_items is a special case: the heuristic extractor (ocr_extraction.py)
has no table-parsing logic at all, so this field is ALWAYS unresolved
after pass 1 and always gets sent here (see ALL_VERIFIABLE_FIELDS /
heuristic confidence check in tasks.py). Unlike every other field, its
"value" is a JSON array of objects, not a scalar -- the prompt and the
result-coercion logic both need to special-case it.
"""

import base64
import json

from groq import Groq

from app.core.config import settings
from app.services.field_sanitizing import normalize_gstin
from app.services.llm_quota import call_with_quota_guard

_client: Groq | None = None


def get_groq_client() -> Groq:
    global _client
    if _client is None:
        # SDK retries are switched off per call in call_with_quota_guard (llm_quota.py):
        # per-minute 429s are retried there, and a daily-cap 429 fails fast so the
        # Celery task can requeue instead of finishing the invoice degraded.
        _client = Groq(api_key=settings.groq_api_key, max_retries=5, timeout=90.0)
    return _client


FIELD_DESCRIPTIONS = {
    "supplier_gstin": (
        "The 15-character GSTIN of the SUPPLIER/SELLER who ISSUED this invoice, printed with the "
        "supplier's name and address at the top. NOT the buyer's / 'Bill To' / 'Ship To' / consignee GSTIN"
    ),
    "supplier_name": "The name of the supplier/seller business issuing this invoice",
    "invoice_number": "The invoice number/ID",
    "invoice_date": "The invoice date, in YYYY-MM-DD format",
    "total_amount": "The final grand total amount payable (not the subtotal)",
    "subtotal_amount": "The subtotal amount, before tax",
    "cgst_amount": "The CGST (Central GST) tax amount, if present",
    "sgst_amount": "The SGST (State GST) tax amount, if present",
    "igst_amount": "The IGST (Integrated GST) tax amount, if present",
    "payment_terms": "The stated payment terms (e.g. 'Net 30 days')",
    "line_items": (
        "The invoice's line-item table (each row billed: description, "
        "quantity, unit price, line amount, HSN code if shown)"
    ),
}

# Fields whose "value" is an array of objects rather than a scalar string.
# Only line_items today, but keeping this as a set (not a single hardcoded
# check) in case another table-shaped field shows up later.
LIST_VALUED_FIELDS = {"line_items"}


def _build_field_instructions(
    field_names: list[str], heuristic_values: dict, exclude_values: dict | None = None
) -> str:
    exclude_values = exclude_values or {}
    lines = []
    for name in field_names:
        desc = FIELD_DESCRIPTIONS.get(name, name)
        if name in LIST_VALUED_FIELDS:
            lines.append(
                f'- "{name}": {desc}. '
                f'The "value" for this field must be a JSON ARRAY of objects, '
                f"each shaped exactly as: "
                f'{{"description": string, "quantity": number or null, '
                f'"unit_price": number or null, "amount": number or null, '
                f'"hsn_code": string or null}}. '
                f"Use null for a sub-field you cannot read, and an empty array "
                f"[] if there is no line-item table on the invoice at all. "
                f"Do not wrap numbers in currency symbols or commas."
            )
        else:
            heuristic_value = heuristic_values.get(name)
            line = (
                f'- "{name}": {desc} (heuristic extraction found: {heuristic_value!r})'
            )
            banned = exclude_values.get(name)
            if banned:
                line += (
                    f" Do NOT answer with any of these values, they belong to someone else on the "
                    f"invoice (the buyer): {', '.join(banned)}."
                )
            lines.append(line)
    return "\n".join(lines)


def verify_fields(
    image_bytes: bytes,
    field_names: list[str],
    heuristic_values: dict,
    exclude_values: dict[str, list[str]] | None = None,
    usage_sink: dict | None = None,
) -> dict:
    """
    Returns {field_name: {"value": ..., "confidence": float, "agrees_with_heuristic": bool}}
    for each requested field the model could find. Fields it couldn't
    locate on the invoice are omitted from the result entirely --
    callers should treat a missing key as "still unresolved", not as a
    null value, since those are different things (not found vs. found-as-empty).

    usage_sink: optional dict; filled with prompt/completion/total token counts of the call.
    exclude_values: {field_name: [values the model must not return]}. Used to keep the
    buyer's GSTIN out of supplier_gstin. Enforced both in the prompt AND after parsing,
    because a prompt is only a request.

    Raises llm_quota.LLMQuotaExhausted when the daily token cap is reached; the caller
    (tasks.py) requeues the task instead of finishing degraded.

    For list-valued fields (line_items), "value" is a list of dicts and
    "agrees_with_heuristic" is always None -- there's no heuristic value
    to compare against, since the heuristic extractor never attempts
    line-item parsing.
    """
    if not field_names:
        return {}

    if not settings.groq_api_key:
        # no key configured -- verification pass is a no-op, not a crash.
        # Every invoice stays on the heuristic-only path (Phase 1 behavior)
        # until GROQ_API_KEY is set.
        return {}

    client = get_groq_client()
    image_b64 = base64.b64encode(image_bytes).decode("utf-8")

    field_list = _build_field_instructions(
        field_names, heuristic_values, exclude_values
    )

    prompt = f"""You are verifying fields extracted from a GST invoice image by a first-pass OCR system.
For each field below, look at the invoice image and determine the correct value.

Fields to verify:
{field_list}

Respond with ONLY a JSON object, no other text, no markdown code fences. Structure:
{{
  "field_name": {{"value": <the correct value -- a string for ordinary fields, null if not present on the invoice, or a JSON array for line_items as described above>, "confidence": 0.0 to 1.0}},
  ...
}}

Include an entry only for fields you can actually see on the invoice or confidently determine are absent (for line_items, include it with value: [] if there is genuinely no line-item table)."""

    response = call_with_quota_guard(
        client,
        lambda c: c.chat.completions.create(
            model=settings.groq_vision_model,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{image_b64}"},
                        },
                    ],
                }
            ],
            temperature=0.1,  # low temperature -- this is extraction, not creative generation
        ),
    )

    usage = getattr(response, "usage", None)
    if usage_sink is not None and usage is not None:
        # lets the pipeline record what each invoice really costs against the daily token budget
        for k in ("prompt_tokens", "completion_tokens", "total_tokens"):
            usage_sink[k] = getattr(usage, k, None)

    raw_content = response.choices[0].message.content.strip()
    # models sometimes wrap JSON in code fences despite instructions not to
    if raw_content.startswith("```"):
        raw_content = raw_content.strip("`")
        if raw_content.startswith("json"):
            raw_content = raw_content[4:]
        raw_content = raw_content.strip()

    try:
        parsed = json.loads(raw_content)
    except json.JSONDecodeError:
        # verification pass failing to parse is not fatal -- fall back to
        # heuristic-only results for this invoice rather than crashing the task
        return {}

    banned_gstins = {
        normalize_gstin(v) for v in (exclude_values or {}).get("supplier_gstin", [])
    }

    result = {}
    for field_name in field_names:
        if field_name not in parsed:
            continue
        entry = parsed[field_name]
        if not isinstance(entry, dict):
            continue  # malformed entry: treat as unresolved
        value = entry.get("value")

        if field_name in LIST_VALUED_FIELDS:
            # Accept [] (explicitly "no line items") but reject None/missing
            # and anything that isn't actually a list -- a malformed response
            # here should fall through to "unresolved", same as any other
            # field the model couldn't produce a usable answer for.
            if not isinstance(value, list):
                continue
            cleaned_items = _clean_line_items(value)
            result[field_name] = {
                "value": cleaned_items,
                "confidence": _clean_confidence(entry.get("confidence")),
                # no heuristic line-item value exists to compare against
                "agrees_with_heuristic": None,
            }
            continue

        if value is None:
            continue
        if field_name == "supplier_gstin" and normalize_gstin(value) in banned_gstins:
            continue  # the model returned the buyer's GSTIN: leave the field unresolved
        heuristic_value = heuristic_values.get(field_name)
        result[field_name] = {
            "value": value,
            "confidence": _clean_confidence(entry.get("confidence")),
            "agrees_with_heuristic": (
                str(value).strip().lower() == str(heuristic_value).strip().lower()
                if heuristic_value is not None
                else None
            ),
        }

    return result


def _clean_confidence(raw) -> float:
    """float in [0, 1]; the model sometimes emits strings like '0.9' or nonsense."""
    try:
        return min(1.0, max(0.0, float(raw)))
    except (TypeError, ValueError):
        return 0.7


def _clean_line_items(raw_items: list) -> list[dict]:
    """
    Defensive normalization of the model's line-item array: drops anything
    that isn't a dict, fills missing sub-fields with None rather than
    letting a KeyError reach the caller, and strips common currency-string
    noise (commas, Rs./INR/₹ prefixes) from the numeric sub-fields so
    downstream Decimal/float coercion (InvoiceFieldCorrection.LineItem)
    doesn't choke on "Rs. 20,000.00" style values a model might emit
    despite the prompt asking for bare numbers.
    """
    cleaned = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        cleaned.append(
            {
                "description": item.get("description") or "",
                "quantity": _clean_number(item.get("quantity")),
                "unit_price": _clean_number(item.get("unit_price")),
                "amount": _clean_number(item.get("amount")),
                "hsn_code": item.get("hsn_code"),
            }
        )
    return cleaned


def _clean_number(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return value
    text = str(value).strip()
    text = text.replace(",", "")
    for prefix in ("rs.", "rs", "inr", "₹"):
        if text.lower().startswith(prefix):
            text = text[len(prefix) :].strip()
    try:
        return float(text)
    except ValueError:
        return None
