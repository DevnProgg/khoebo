import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_membership, require_capability, require_roles
from app.core.capabilities import Capability
from app.db.session import get_db
from app.models.business import BusinessMember
from app.models.enums import MemberRole
from app.models.services import Service
from app.schemas.services import ServiceCreate, ServiceOut, ServiceUpdate

router = APIRouter(prefix="/businesses/{business_id}", tags=["services"])


def _get_service(db: Session, business_id: uuid.UUID, service_id: uuid.UUID) -> Service:
    service = db.scalar(
        select(Service).where(Service.business_id == business_id, Service.id == service_id)
    )
    if service is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Service not found")
    return service


@router.post("/services", response_model=ServiceOut, status_code=status.HTTP_201_CREATED)
def create_service(
    payload: ServiceCreate,
    membership: BusinessMember = Depends(get_membership),
    db: Session = Depends(get_db),
) -> Service:
    require_roles(membership, MemberRole.owner, MemberRole.admin)
    require_capability(membership, Capability.services)
    service = Service(
        business_id=membership.business_id,
        name=payload.name.strip(),
        description=payload.description,
        unit_price=payload.unit_price,
    )
    db.add(service)
    db.commit()
    db.refresh(service)
    return service


@router.get("/services", response_model=list[ServiceOut])
def list_services(
    membership: BusinessMember = Depends(get_membership),
    db: Session = Depends(get_db),
    search: str | None = Query(default=None, max_length=255),
    include_inactive: bool = False,
) -> list[Service]:
    require_capability(membership, Capability.services)
    query = select(Service).where(Service.business_id == membership.business_id)
    if not include_inactive:
        query = query.where(Service.is_active.is_(True))
    if search:
        query = query.where(Service.name.ilike(f"%{search.strip()}%"))
    return list(db.scalars(query.order_by(Service.name)).all())


@router.get("/services/{service_id}", response_model=ServiceOut)
def get_service(
    service_id: uuid.UUID,
    membership: BusinessMember = Depends(get_membership),
    db: Session = Depends(get_db),
) -> Service:
    require_capability(membership, Capability.services)
    return _get_service(db, membership.business_id, service_id)


@router.patch("/services/{service_id}", response_model=ServiceOut)
def update_service(
    service_id: uuid.UUID,
    payload: ServiceUpdate,
    membership: BusinessMember = Depends(get_membership),
    db: Session = Depends(get_db),
) -> Service:
    require_roles(membership, MemberRole.owner, MemberRole.admin)
    require_capability(membership, Capability.services)
    service = _get_service(db, membership.business_id, service_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(service, field, value)
    db.commit()
    db.refresh(service)
    return service


@router.delete("/services/{service_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_service(
    service_id: uuid.UUID,
    membership: BusinessMember = Depends(get_membership),
    db: Session = Depends(get_db),
) -> None:
    require_roles(membership, MemberRole.owner, MemberRole.admin)
    require_capability(membership, Capability.services)
    service = _get_service(db, membership.business_id, service_id)
    service.is_active = False
    db.commit()
