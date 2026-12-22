from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.router_schema import RouterConnectionTestRequest, RouterCreate, RouterUpdate
from ..services import router_service
from ..services.router_state_service import collect_and_store_state
from .dependencies import current_user, require_admin

router = APIRouter(prefix="/routers", tags=["routers"])


@router.get("", dependencies=[Depends(require_admin)])
def list_routers(db: Session = Depends(get_db)):
    return router_service.list_routers(db)


@router.post("", dependencies=[Depends(require_admin)])
def create_router(data: RouterCreate, db: Session = Depends(get_db), actor=Depends(require_admin)):
    return router_service.create_router(db, data, created_by=actor.user_id)


@router.put("/{router_id}", dependencies=[Depends(require_admin)])
def update_router(router_id: str, data: RouterUpdate, db: Session = Depends(get_db)):
    try:
        return router_service.update_router(db, router_id, data)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/active", dependencies=[Depends(current_user)])
def active_router(db: Session = Depends(get_db)):
    row = router_service.get_active_router(db)
    return {key: row[key] for key in ("router_id", "router_code", "router_name")} if row else None


@router.get("/available", dependencies=[Depends(current_user)])
def available_routers(db: Session = Depends(get_db)):
    return [{"router_id": row["router_id"], "router_code": row["router_code"], "router_name": row["router_name"]}
            for row in router_service.list_routers(db) if row["administrative_status"] == "active"]


@router.post("/{router_id}/test-connection", dependencies=[Depends(require_admin)])
def test_connection(router_id: str, data: RouterConnectionTestRequest | None = None, db: Session = Depends(get_db)):
    try:
        return router_service.test_router_connection(db, router_id, data.secret_value if data else None)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{router_id}/collect-baseline", dependencies=[Depends(require_admin)])
def collect_baseline(router_id: str, db: Session = Depends(get_db)):
    router_obj = router_service.get_router(db, router_id)
    if not router_obj:
        raise HTTPException(status_code=404, detail="Router not found.")
    state = collect_and_store_state(db, router=router_obj, collection_phase="baseline", command_codes=[])
    return {"state_id": state.state_id, "collection_status": state.collection_status, "message": state.router_status}
