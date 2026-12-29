"""Thin PostgREST client. User calls forward the caller's own token, so Postgres row level security decides what they can see."""
from typing import Any

import httpx
from fastapi import HTTPException

from .config import get_settings

_client = httpx.Client(timeout=20)


def _headers(token: str | None, *, service: bool = False, prefer: str | None = None) -> dict[str, str]:
    s = get_settings()
    key = s.supabase_service_role_key if service else s.supabase_anon_key
    h = {"apikey": key, "Authorization": f"Bearer {key if service else token}", "Content-Type": "application/json"}
    if prefer:
        h["Prefer"] = prefer
    return h


def _check(r: httpx.Response) -> Any:
    if r.status_code >= 400:
        try:
            detail = r.json().get("message") or r.text
        except Exception:
            detail = r.text
        status = 403 if r.status_code in (401, 403) else 409 if r.status_code == 409 else 400 if r.status_code < 500 else 502
        raise HTTPException(status, detail)
    return r.json() if r.content else None


def select(table: str, params: dict[str, str], token: str | None = None, *, service: bool = False) -> list[dict]:
    r = _client.get(f"{get_settings().supabase_url}/rest/v1/{table}", params=params, headers=_headers(token, service=service))
    return _check(r)


def insert(table: str, rows: list[dict] | dict, token: str | None = None, *, service: bool = False, ignore_duplicates: bool = False) -> Any:
    prefer = "return=representation" + (",resolution=ignore-duplicates" if ignore_duplicates else "")
    r = _client.post(f"{get_settings().supabase_url}/rest/v1/{table}", json=rows, headers=_headers(token, service=service, prefer=prefer))
    return _check(r)


def update(table: str, match: dict[str, str], values: dict, *, service: bool = True) -> Any:
    r = _client.patch(
        f"{get_settings().supabase_url}/rest/v1/{table}",
        params=match,
        json=values,
        headers=_headers(None, service=service, prefer="return=representation"),
    )
    return _check(r)


def rpc(fn: str, args: dict, token: str) -> Any:
    r = _client.post(f"{get_settings().supabase_url}/rest/v1/rpc/{fn}", json=args, headers=_headers(token))
    return _check(r)
