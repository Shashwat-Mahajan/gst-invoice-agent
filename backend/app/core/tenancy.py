"""
Every query against an org-scoped table goes through here instead of
raw session.query(). This is the single choke point for tenant isolation —
if a route forgets to scope a query, it fails loudly here rather than
silently leaking another org's data.
"""

from sqlalchemy.orm import Session


class TenantContext:
    def __init__(self, organization_id, user_id, role):
        self.organization_id = organization_id
        self.user_id = user_id
        self.role = role


def scoped_query(db: Session, model, tenant: TenantContext):
    if not hasattr(model, "organization_id"):
        raise ValueError(
            f"{model.__name__} is not org-scoped — did you forget OrgScopedMixin?"
        )
    return db.query(model).filter(model.organization_id == tenant.organization_id)
