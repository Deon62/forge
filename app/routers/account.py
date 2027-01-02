import time
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, BackgroundTasks, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, EmailStr

from .. import emails
from ..auth import CurrentUser, User
from ..config import get_settings

router = APIRouter(prefix="/auth", tags=["account"])

_last_sent: dict[str, float] = {}
_COOLDOWN = 60


class Forgot(BaseModel):
    email: EmailStr


def _reset_link(email: str) -> tuple[str, str | None] | None:
    """Asks Supabase for a one-time recovery link. Returns (link, name), or None if there is no such account."""
    s = get_settings()
    hdr = {"apikey": s.supabase_service_role_key, "Authorization": f"Bearer {s.supabase_service_role_key}"}
    redirect = f"{s.base_url}/auth/reset"
    try:
        r = httpx.post(f"{s.supabase_url}/auth/v1/admin/generate_link", headers=hdr, json={"type": "recovery", "email": email, "redirect_to": redirect, "options": {"redirect_to": redirect}}, timeout=15)
    except httpx.HTTPError:
        return None
    if r.status_code != 200:
        return None
    data = r.json()
    link = data.get("action_link")
    name = (data.get("user_metadata") or {}).get("full_name") or (data.get("user") or {}).get("user_metadata", {}).get("full_name")
    return (link, name) if link else None


def _send_reset(email: str):
    found = _reset_link(email)
    if not found:
        return
    s = get_settings()
    subject, body = emails.reset_password(s, name=found[1], link=found[0])
    emails.send(s, email, subject, body)


@router.post("/forgot", status_code=202)
def forgot(body: Forgot, background: BackgroundTasks):
    """Emails a reset link. The answer is always the same so it can't be used to find out who has an account."""
    email = body.email.lower()
    now = time.time()
    if _last_sent.get(email, 0) + _COOLDOWN > now:
        raise HTTPException(429, "Please wait a minute before asking again.")
    _last_sent[email] = now
    if len(_last_sent) > 200:
        _last_sent.clear()
    s = get_settings()
    if s.email_enabled and s.supabase_service_role_key:
        background.add_task(_send_reset, email)
    return {"ok": True, "message": "If that email has a Forge account, a reset link is on its way."}


@router.post("/password-changed", status_code=202)
def password_changed(background: BackgroundTasks, user: User = CurrentUser):
    """The app calls this after a password change so the owner gets a heads-up email."""
    s = get_settings()
    if user.email and s.email_enabled:
        when = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
        subject, html_body = emails.password_changed(s, name=user.name, when=when)
        background.add_task(emails.send, s, user.email, subject, html_body)
    return {"ok": True}


_PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Reset your Forge password</title>
<style>
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#EEF2F0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif;color:#1D1D1F;padding:16px}
.card{width:100%;max-width:420px;background:#fff;border-radius:20px;overflow:hidden;box-shadow:0 10px 40px rgba(15,45,33,.12)}
.top{background:#16290A;padding:28px;text-align:center}.top img{width:72px}.top div{margin-top:10px;font-size:12px;font-weight:600;letter-spacing:6px;color:#84E71C}
.body{padding:32px}h1{margin:0 0 8px;font-size:24px}p{margin:0 0 20px;color:#6E6E73;line-height:22px}
label{display:block;font-size:13px;font-weight:600;margin:0 0 6px}input{width:100%;padding:14px;font-size:16px;border:1px solid #d4d9d6;border-radius:12px;margin-bottom:16px}
input:focus{outline:2px solid #3F7D0A;border-color:#3F7D0A}button{width:100%;padding:15px;font-size:16px;font-weight:600;color:#1F3A05;background:#84E71C;border:0;border-radius:12px;cursor:pointer}
button:disabled{opacity:.6}.err{color:#C0392B;font-size:14px;min-height:20px;margin:0 0 12px}.ok{color:#3F7D0A}
</style></head><body><div class="card"><div class="top"><img src="/static/logo-white.png" alt="Forge"><div>FORGE</div></div><div class="body">
<div id="form"><h1>Choose a new password</h1><p>Use at least 8 characters.</p>
<label for="a">New password</label><input id="a" type="password" autocomplete="new-password">
<label for="b">Repeat it</label><input id="b" type="password" autocomplete="new-password">
<div class="err" id="err"></div><button id="go">Save password</button></div>
<div id="done" hidden><h1>Password updated</h1><p class="ok">You can close this page and log in to Forge with your new password.</p></div>
</div></div>
<script>
const SUPA=__SUPABASE_URL__,KEY=__ANON_KEY__;
const hash=new URLSearchParams(location.hash.slice(1));const token=hash.get('access_token');
const err=document.getElementById('err'),go=document.getElementById('go');
if(!token){document.getElementById('form').innerHTML='<h1>This link has expired</h1><p>Open Forge, tap "Forgot password?" and ask for a new link.</p>';}
go.onclick=async()=>{
  const a=document.getElementById('a').value,b=document.getElementById('b').value;err.textContent='';
  if(a.length<8){err.textContent='Use at least 8 characters.';return}
  if(a!==b){err.textContent='The two passwords don\\'t match.';return}
  go.disabled=true;
  try{
    const r=await fetch(SUPA+'/auth/v1/user',{method:'PUT',headers:{apikey:KEY,Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify({password:a})});
    if(!r.ok){const j=await r.json().catch(()=>({}));throw new Error(j.msg||j.message||'Could not save the password. The link may have expired.')}
    history.replaceState(null,'',location.pathname);
    document.getElementById('form').hidden=true;document.getElementById('done').hidden=false;
  }catch(e){err.textContent=e.message;go.disabled=false}
};
</script></body></html>"""


@router.get("/reset", response_class=HTMLResponse, include_in_schema=False)
def reset_page():
    import json

    s = get_settings()
    page = _PAGE.replace("__SUPABASE_URL__", json.dumps(s.supabase_url)).replace("__ANON_KEY__", json.dumps(s.supabase_anon_key))
    return HTMLResponse(page, headers={"Referrer-Policy": "no-referrer", "Cache-Control": "no-store"})
