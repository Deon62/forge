"""The shared ledger log. It is append-only: there is no update or delete, here or in the database."""
from fastapi import APIRouter, HTTPException, Query

from .. import db
from ..auth import CurrentUser, User
from ..schemas import EventBatch

router = APIRouter(prefix="/partnerships/{partnership_id}/events", tags=["events"])

MAX_EVENT_BYTES = 200_000


def _seat(user: User, partnership_id: str) -> str:
    rows = db.select("partnership_members", {"select": "partner", "partnership_id": f"eq.{partnership_id}", "limit": "1"}, user.token)
    if not rows:
        raise HTTPException(403, "You are not a member of this partnership")
    return rows[0]["partner"]


@router.get("")
def list_events(partnership_id: str, after: str | None = Query(default=None, description="Only events with ts after this ISO time"), limit: int = Query(default=1000, ge=1, le=1000), offset: int = Query(default=0, ge=0), user: User = CurrentUser):
    _seat(user, partnership_id)
    params = {"select": "payload", "partnership_id": f"eq.{partnership_id}", "order": "ts.asc,id.asc", "limit": str(limit), "offset": str(offset)}
    if after:
        params["ts"] = f"gt.{after}"
    return {"events": [r["payload"] for r in db.select("ledger_events", params, user.token)]}


@router.post("", status_code=201)
def append_events(partnership_id: str, batch: EventBatch, user: User = CurrentUser):
    seat = _seat(user, partnership_id)
    rows = []
    for e in batch.events:
        if e.actor != seat:
            raise HTTPException(403, f"Event {e.id} is attributed to {e.actor}, but you are {seat}")
        payload = e.model_dump()
        if len(str(payload)) > MAX_EVENT_BYTES:
            raise HTTPException(413, f"Event {e.id} is too large")
        rows.append({"id": e.id, "partnership_id": partnership_id, "partner": e.actor, "ts": e.ts, "payload": payload})
    db.insert("ledger_events", rows, user.token, ignore_duplicates=True)
    return {"accepted": len(rows)}
