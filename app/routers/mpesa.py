from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Request

from .. import db, mpesa
from ..auth import CurrentUser, User
from ..config import get_settings
from ..schemas import StkRequest

router = APIRouter(prefix="/mpesa", tags=["mpesa"])


def _require_enabled():
    if not get_settings().mpesa_enabled:
        raise HTTPException(503, "M-Pesa is not configured on this server")


@router.post("/stkpush", status_code=201)
def stk_push(body: StkRequest, user: User = CurrentUser):
    """Sends the payment prompt to the partner's phone. Recording the deposit in the ledger happens once it succeeds."""
    _require_enabled()
    s = get_settings()
    seats = db.select("partnership_members", {"select": "partner", "partnership_id": f"eq.{body.partnership_id}", "limit": "1"}, user.token)
    if not seats:
        raise HTTPException(403, "You are not a member of this partnership")
    if seats[0]["partner"] != body.partner:
        raise HTTPException(403, "You can only deposit as yourself")
    result = mpesa.stk_push(s, phone=body.phone, amount=body.amount_kes, reference="FORGE", description="Deposit")
    row = db.insert(
        "mpesa_deposits",
        {
            "partnership_id": body.partnership_id,
            "partner": body.partner,
            "phone": body.phone,
            "amount_kes": body.amount_kes,
            "target_account_id": body.target_account_id,
            "checkout_request_id": result["CheckoutRequestID"],
            "merchant_request_id": result["MerchantRequestID"],
            "status": "pending",
        },
        user.token,
    )
    return {"deposit": row[0], "message": result.get("CustomerMessage")}


@router.post("/callback/{secret}")
async def callback(secret: str, request: Request):
    """Called by Safaricom. The secret in the path is the only gate, so it must be long and random."""
    s = get_settings()
    if not s.mpesa_callback_secret or secret != s.mpesa_callback_secret:
        raise HTTPException(404, "Not found")
    parsed = mpesa.parse_callback(await request.json())
    if not parsed["checkout_request_id"]:
        return {"ResultCode": 0, "ResultDesc": "Ignored"}
    db.update(
        "mpesa_deposits",
        {"checkout_request_id": f"eq.{parsed['checkout_request_id']}", "status": "eq.pending"},
        {
            "status": parsed["status"],
            "result_desc": parsed["result_desc"],
            "mpesa_receipt": parsed["mpesa_receipt"],
            "paid_amount": parsed["paid_amount"],
            "completed_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return {"ResultCode": 0, "ResultDesc": "Accepted"}


@router.get("/deposits")
def deposits(partnership_id: str, user: User = CurrentUser):
    rows = db.select(
        "mpesa_deposits",
        {"select": "*", "partnership_id": f"eq.{partnership_id}", "order": "created_at.desc", "limit": "50"},
        user.token,
    )
    return {"deposits": rows}
