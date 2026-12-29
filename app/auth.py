"""Authentication: the app logs in with Supabase Auth, then sends its access token here. We ask Supabase who it belongs to."""
import time
from dataclasses import dataclass

import httpx
from fastapi import Depends, Header, HTTPException

from .config import get_settings

_cache: dict[str, tuple[float, "User"]] = {}
_TTL = 60


@dataclass
class User:
    id: str
    email: str | None
    name: str | None
    token: str


def current_user(authorization: str | None = Header(default=None)) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(401, "Missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    hit = _cache.get(token)
    if hit and hit[0] > time.time():
        return hit[1]
    s = get_settings()
    try:
        r = httpx.get(f"{s.supabase_url}/auth/v1/user", headers={"apikey": s.supabase_anon_key, "Authorization": f"Bearer {token}"}, timeout=10)
    except httpx.HTTPError:
        raise HTTPException(502, "Could not reach the auth service")
    if r.status_code != 200:
        raise HTTPException(401, "Invalid or expired token")
    data = r.json()
    user = User(id=data["id"], email=data.get("email"), name=(data.get("user_metadata") or {}).get("full_name"), token=token)
    if len(_cache) > 500:
        _cache.clear()
    _cache[token] = (time.time() + _TTL, user)
    return user


CurrentUser = Depends(current_user)
