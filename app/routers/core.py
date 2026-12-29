from fastapi import APIRouter, HTTPException

from .. import db
from ..auth import CurrentUser, User
from ..schemas import PartnershipCreate, PartnershipJoin

router = APIRouter()


@router.get("/health")
def health():
    return {"status": "ok", "service": "forge-api"}


@router.get("/me")
def me(user: User = CurrentUser):
    """The signed-in user and, if they hold one, their partner seat."""
    rows = db.select("partnership_members", {"select": "partnership_id,partner", "limit": "1"}, user.token)
    seat = rows[0] if rows else None
    return {"id": user.id, "email": user.email, "name": user.name, "membership": seat}


@router.post("/partnerships", status_code=201)
def create_partnership(body: PartnershipCreate, user: User = CurrentUser):
    existing = db.select("partnership_members", {"select": "partnership_id", "limit": "1"}, user.token)
    if existing:
        raise HTTPException(409, "You already belong to a partnership")
    pid = db.rpc("create_partnership", {"p_name": body.name, "p_partner": body.partner}, user.token)
    return {"partnership_id": pid, "partner": body.partner}


@router.post("/partnerships/join")
def join_partnership(body: PartnershipJoin, user: User = CurrentUser):
    db.rpc("join_partnership", {"p_id": body.partnership_id, "p_partner": body.partner}, user.token)
    return {"partnership_id": body.partnership_id, "partner": body.partner}
