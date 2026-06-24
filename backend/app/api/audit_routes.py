from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..services.audit_service import audit_log_to_dict, list_audit_logs

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("")
def audit_logs(db: Session = Depends(get_db)):
    rows = list_audit_logs(db)
    return [audit_log_to_dict(db, row) for row in rows]
