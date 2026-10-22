"""
Phase 3 -- duplicate detection. Two independent layers, run in order:

1. Exact match: same org + supplier_gstin + invoice_number + total_amount
   already exists in the invoices table. Cheap (one indexed-ish DB query),
   catches the common case of someone uploading the identical invoice
   twice. Runs first so a confirmed exact match can skip the embedding
   call entirely.

2. Near match: embedding similarity via ChromaDB, scoped to the same
   org, finds CANDIDATES; duplicate_rules.is_near_duplicate then confirms
   them against the actual fields. (Embedding similarity alone flagged
   12% of unique benchmark invoices: similar supplier names or digit-only
   text look "close" to the model.) Every invoice gets indexed into Chroma
   after extraction regardless of its own duplicate_status, so later
   invoices can still match against it.

Both checks only ever SET duplicate_status/duplicate_of_invoice_id on
the invoice being processed -- this module never modifies any other
invoice's row, and never blocks/rejects anything itself. What happens
with that status (routing to NEEDS_REVIEW, blocking approval, etc.) is
the caller's decision, kept in tasks.py.
"""

import logging

from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.vector_store import get_chroma_client
from app.models.invoice import Invoice
from app.services.duplicate_rules import is_near_duplicate

logger = logging.getLogger(__name__)

COLLECTION_NAME = "invoices"
# how many nearest embeddings to confirm against the field rules (was 3; the rules
# reject most candidates, so look a little deeper)
NEAR_CANDIDATES = 10

# Explicit embedding function -- get_or_create_collection() does NOT fall
# back to a default on its own; omitting this (the original bug here)
# makes every query/upsert fail with "You must provide an embedding
# function to compute embeddings."
#
# embedding_functions.DefaultEmbeddingFunction() is ALSO broken in this
# specific setup: with chromadb-client (the thin client package this
# project uses, not the full chromadb package), calling it returns None
# instead of a usable embedding function -- confirmed directly against
# the running container. ONNXMiniLM_L6_V2 is the actual underlying class
# it's meant to wrap, and calling it directly works (confirmed: produces
# a real 384-dim vector). Requires 'onnxruntime' and 'tokenizers' in
# requirements.txt (added specifically for this). Runs locally, free, no
# API key, no per-call network cost. On first use only, it downloads the
# model (~80MB) to a local cache -- confirmed this takes a few minutes
# over this environment's connection; every call after that is fast and
# needs no network.
_embedding_fn = ONNXMiniLM_L6_V2()

_collection = None


def _get_collection():
    global _collection
    if _collection is None:
        client = get_chroma_client()
        _collection = client.get_or_create_collection(
            name=COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
            embedding_function=_embedding_fn,
        )
    return _collection


def _build_embedding_text(invoice: Invoice) -> str:
    """
    What actually gets embedded. Deliberately narrow -- just the fields
    that identify THIS invoice as a specific transaction, not broad
    content like line items or payment terms that would make every
    invoice from the same supplier look like a near-duplicate of every
    other one.
    """
    parts = [
        invoice.supplier_name or "",
        invoice.supplier_gstin or "",
        invoice.invoice_number or "",
        str(invoice.total_amount) if invoice.total_amount is not None else "",
        invoice.invoice_date.isoformat() if invoice.invoice_date else "",
    ]
    return " ".join(p for p in parts if p)


def _rule_fields(invoice: Invoice) -> dict:
    return {
        "supplier_gstin": invoice.supplier_gstin,
        "supplier_name": invoice.supplier_name,
        "invoice_number": invoice.invoice_number,
        "invoice_date": invoice.invoice_date,
        "total_amount": invoice.total_amount,
    }


def check_exact_duplicate(db: Session, invoice: Invoice) -> Invoice | None:
    """
    Returns the existing Invoice this one exactly matches, or None.
    Requires supplier_gstin, invoice_number, and total_amount to all be
    present -- an invoice missing any of these can't be exact-matched
    (falls through to the near-duplicate check instead).
    """
    if not (
        invoice.supplier_gstin
        and invoice.invoice_number
        and invoice.total_amount is not None
    ):
        return None

    return (
        db.query(Invoice)
        .filter(
            Invoice.organization_id == invoice.organization_id,
            Invoice.id != invoice.id,
            Invoice.supplier_gstin == invoice.supplier_gstin,
            Invoice.invoice_number == invoice.invoice_number,
            Invoice.total_amount == invoice.total_amount,
        )
        .first()
    )


def check_near_duplicate(db: Session, invoice: Invoice) -> tuple[str, float] | None:
    """
    Queries ChromaDB for the nearest existing embeddings within the same
    org, then keeps only a candidate that the field rules confirm
    (duplicate_rules.is_near_duplicate). Returns (matched_invoice_id,
    distance) or None. Returns None (not an error) if the collection is
    empty or Chroma is unreachable -- duplicate detection degrading
    gracefully shouldn't take down extraction, same pattern as the LLM
    verification pass failing gracefully elsewhere in this pipeline.
    """
    embedding_text = _build_embedding_text(invoice)
    if not embedding_text:
        return None

    try:
        collection = _get_collection()
        results = collection.query(
            query_texts=[embedding_text],
            n_results=NEAR_CANDIDATES,
            where={"organization_id": str(invoice.organization_id)},
        )
    except Exception:
        logger.exception(
            "Chroma query failed during duplicate detection; skipping near-match check for invoice %s",
            invoice.id,
        )
        return None

    ids = results.get("ids", [[]])[0]
    distances = results.get("distances", [[]])[0]
    mine = _rule_fields(invoice)

    for matched_id, distance in zip(ids, distances):
        if matched_id == str(invoice.id):
            # Shouldn't normally happen (this invoice isn't indexed yet
            # at the point this is called), but a rerun of an already
            # indexed invoice does hit it.
            continue
        if distance > settings.duplicate_similarity_threshold:
            continue
        candidate = (
            db.query(Invoice)
            .filter(
                Invoice.id == matched_id,
                Invoice.organization_id == invoice.organization_id,
            )
            .first()
        )
        if candidate is None:
            continue  # stale index entry for a row that no longer exists
        if is_near_duplicate(mine, _rule_fields(candidate)):
            return matched_id, distance

    return None


def index_invoice(invoice: Invoice) -> None:
    """
    Add/update this invoice's embedding in Chroma. Called for every
    invoice after extraction, regardless of its own duplicate_status --
    a duplicate still needs to be indexed so a THIRD copy can be caught
    against either of the first two.
    """
    embedding_text = _build_embedding_text(invoice)
    if not embedding_text:
        return

    try:
        collection = _get_collection()
        collection.upsert(
            ids=[str(invoice.id)],
            documents=[embedding_text],
            metadatas=[{"organization_id": str(invoice.organization_id)}],
        )
    except Exception:
        logger.exception(
            "Chroma upsert failed while indexing invoice %s; it will not be matchable as a near-duplicate target until this succeeds",
            invoice.id,
        )


def detect_duplicates(db: Session, invoice: Invoice) -> None:
    """
    Runs both checks and sets invoice.duplicate_status /
    invoice.duplicate_of_invoice_id directly on the passed-in object.
    Does NOT commit -- caller (tasks.py) commits as part of its existing
    transaction, same pattern as validation and audit logging elsewhere
    in this pipeline. Always indexes the invoice afterward, whether or
    not a duplicate was found.
    """
    exact_match = check_exact_duplicate(db, invoice)
    if exact_match is not None:
        invoice.duplicate_status = "exact"
        invoice.duplicate_of_invoice_id = exact_match.id
    else:
        near_match = check_near_duplicate(db, invoice)
        if near_match is not None:
            matched_id, distance = near_match
            invoice.duplicate_status = "near"
            invoice.duplicate_of_invoice_id = matched_id
            logger.info(
                "Near-duplicate detected: invoice %s ~ %s (distance %.4f)",
                invoice.id,
                matched_id,
                distance,
            )
        else:
            invoice.duplicate_status = "none"
            invoice.duplicate_of_invoice_id = None  # a rerun must clear a stale flag

    index_invoice(invoice)
