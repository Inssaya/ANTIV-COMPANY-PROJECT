# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Audit-trail helper for intervention corrections."""
from sqlalchemy.orm import Session

from .models import InterventionAudit


def record_changes(db: Session, intervention_id: int, user_id: int, changes: dict[str, tuple]) -> None:
    """Stage one audit row per changed field. Values are stored as strings
    (old, new); the caller commits."""
    for field, (old, new) in changes.items():
        db.add(
            InterventionAudit(
                intervention_id=intervention_id,
                changed_by=user_id,
                field_changed=field,
                old_value=None if old is None else str(old),
                new_value=None if new is None else str(new),
            )
        )
