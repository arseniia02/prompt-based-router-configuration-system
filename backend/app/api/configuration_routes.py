from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.network_policy import NetworkPolicy
from ..schemas.configuration_schema import DeploymentAuthorizationRequest, GenerateConfigurationRequest
from ..services.configuration_service import process_configuration_request
from ..services.request_service import authorize, persist_generation
from .dependencies import current_session, require_engineer

router = APIRouter(prefix="/configuration", tags=["configuration"])


def _domain_label(value: str) -> str:
    labels = {
        "access_control": "Access Control List (ACL)",
        "connectivity": "Connectivity",
        "interface": "Interface",
        "nat": "Network Address Translation (NAT)",
        "network_segmentation": "Network Segmentation (VLAN)",
        "routing": "Routing",
        "services": "Services",
        "vlan": "VLAN",
    }
    return labels.get(value, value.replace("_", " ").title())


@router.get("/domains", dependencies=[Depends(require_engineer)])
def list_configuration_domains(db: Session = Depends(get_db)):
    rows = (
        db.query(NetworkPolicy.configuration_domain)
        .filter(NetworkPolicy.is_active.is_(True))
        .distinct()
        .order_by(NetworkPolicy.configuration_domain.asc())
        .all()
    )
    return [{"value": row[0], "label": _domain_label(row[0])} for row in rows]


@router.post("/generate")
def generate_configuration(data: GenerateConfigurationRequest, db: Session = Depends(get_db), actor=Depends(require_engineer)):
    try:
        original = "\n".join([data.request_text, *data.refinement_messages])
        return persist_generation(db, actor, original, process_configuration_request(db, data))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=500,
            detail="Backend database error while generating configuration. Check router state collection status and database constraints.",
        ) from exc


@router.post("/authorize-deployment")
def authorize_deployment(data: DeploymentAuthorizationRequest, db: Session = Depends(get_db),
                         actor=Depends(require_engineer), session=Depends(current_session)):
    try:
        return authorize(db, actor, UUID(data.generation_id), data.password, session.token_digest)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
