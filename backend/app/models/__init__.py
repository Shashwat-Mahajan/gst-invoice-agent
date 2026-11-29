"""
Importing this package registers every model with SQLAlchemy's Base
metadata. This matters because ForeignKey resolution requires the
referenced model to have been imported in that process -- the FastAPI
process happens to import everything via its router chain, but Celery
workers only import what a task explicitly needs, which caused
NoReferencedTableError here. Importing app.models (this file) anywhere
guarantees the full set is registered, regardless of which specific
model the importing code actually uses.
"""

from app.models.organization import Organization  # noqa: F401
from app.models.user import User, UserRole  # noqa: F401
from app.models.audit import AuditLog  # noqa: F401
from app.models.invoice import Invoice, InvoiceStatus  # noqa: F401
from app.models.bank_transaction import BankTransaction  # noqa: F401
from app.models.reminder_draft import ReminderDraft  # noqa: F401
from app.models.invoice_correction import InvoiceCorrection  # noqa: F401
