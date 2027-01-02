"""Forge's transactional emails: one shared layout, one template per message, sent through Resend."""
import html
import logging

import httpx

from .config import Settings

log = logging.getLogger("forge.email")

LIME = "#84E71C"  # brand fill: buttons
ON_LIME = "#1F3A05"  # text on lime
GREEN = "#3F7D0A"  # links on white, readable
DEEP = "#16290A"
INK = "#1D1D1F"
MUTED = "#6E6E73"


def _layout(s: Settings, *, preheader: str, heading: str, paragraphs: list[str], button: tuple[str, str] | None = None, note: str = "") -> str:
    logo = f"{s.base_url}/static/logo-white.png"
    body = "".join(f'<p style="margin:0 0 16px;font-size:16px;line-height:26px;color:{INK}">{p}</p>' for p in paragraphs)
    cta = ""
    if button:
        label, url = button
        cta = (
            f'<table role="presentation" cellpadding="0" cellspacing="0" style="margin:28px 0 8px"><tr><td style="border-radius:12px;background:{LIME}">'
            f'<a href="{html.escape(url, quote=True)}" style="display:inline-block;padding:15px 30px;font-size:16px;font-weight:600;color:{ON_LIME};text-decoration:none;border-radius:12px">{html.escape(label)}</a>'
            f"</td></tr></table>"
            f'<p style="margin:16px 0 0;font-size:13px;line-height:20px;color:{MUTED}">Button not working? Paste this link into your browser:<br>'
            f'<a href="{html.escape(url, quote=True)}" style="color:{GREEN};word-break:break-all">{html.escape(url)}</a></p>'
        )
    note_html = f'<p style="margin:24px 0 0;font-size:13px;line-height:20px;color:{MUTED}">{note}</p>' if note else ""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>{html.escape(heading)}</title></head>
<body style="margin:0;padding:0;background:#EEF2F0;-webkit-font-smoothing:antialiased">
<div style="display:none;max-height:0;overflow:hidden;opacity:0;color:transparent">{html.escape(preheader)}&#8199;&#847;&#8199;&#847;&#8199;&#847;</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#EEF2F0"><tr><td align="center" style="padding:40px 16px">
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:560px;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif">
    <tr><td style="background:{DEEP};border-radius:20px 20px 0 0;padding:34px 40px 30px;text-align:center">
      <img src="{logo}" width="80" alt="Forge" style="display:inline-block;border:0;height:auto">
      <div style="margin-top:14px;font-size:13px;font-weight:600;letter-spacing:6px;color:{LIME}">FORGE</div>
    </td></tr>
    <tr><td style="background:#ffffff;padding:40px 40px 36px;border-radius:0 0 20px 20px">
      <h1 style="margin:0 0 20px;font-size:26px;line-height:34px;font-weight:700;color:{INK};letter-spacing:-0.3px">{html.escape(heading)}</h1>
      {body}{cta}{note_html}
    </td></tr>
    <tr><td style="padding:24px 16px;text-align:center;font-size:12px;line-height:18px;color:{MUTED}">
      Forge &middot; a private partnership ledger for two.<br>You are receiving this because it is about your account.
    </td></tr>
  </table>
</td></tr></table></body></html>"""


def reset_password(s: Settings, *, name: str | None, link: str) -> tuple[str, str]:
    who = html.escape(name) if name else "there"
    body = _layout(
        s,
        preheader="Choose a new password for your Forge account.",
        heading="Reset your password",
        paragraphs=[f"Hi {who},", "Someone asked to reset the password for your Forge account. Tap the button below to choose a new one. The link works once and expires in an hour."],
        button=("Choose a new password", link),
        note="If this wasn't you, you can ignore this email. Your password stays the same.",
    )
    return "Reset your Forge password", body


def password_changed(s: Settings, *, name: str | None, when: str) -> tuple[str, str]:
    who = html.escape(name) if name else "there"
    body = _layout(
        s,
        preheader="Your Forge password was just changed.",
        heading="Your password was changed",
        paragraphs=[f"Hi {who},", f"The password for your Forge account was changed on <strong>{html.escape(when)}</strong>."],
        note="If you didn't do this, reset your password straight away from the Forge sign-in screen and tell your partner.",
    )
    return "Your Forge password was changed", body


def send(s: Settings, to: str, subject: str, html_body: str) -> bool:
    """Sends through Resend. Returns False (and logs) instead of raising, so a mail problem never breaks the app."""
    if not s.email_enabled:
        log.warning("RESEND_API_KEY is not set; email to %s not sent", to)
        return False
    try:
        r = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {s.resend_api_key}"},
            json={"from": s.resend_from, "to": [to], "subject": subject, "html": html_body},
            timeout=15,
        )
    except httpx.HTTPError as e:
        log.error("Resend request failed: %s", e)
        return False
    if r.status_code >= 400:
        log.error("Resend rejected the email (%s): %s", r.status_code, r.text[:300])
        return False
    return True
