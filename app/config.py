import hashlib
import hmac
import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    supabase_url: str = "https://pjdcuwyjzhmtdtiofjul.supabase.co"
    # The anon key is public by design (it ships inside the app), so it is safe to keep here.
    supabase_anon_key: str = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InBqZGN1d3lqemhtdGR0aW9manVsIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTg5MDE3MTIsImV4cCI6MjExNDQ3NzcxMn0.aV1KWzyqy_kRQQ5J8AQZ68LMEWYcjgK7oZMvm7pazLg"
    supabase_service_role_key: str = ""
    cors_origins: str = "*"

    resend_api_key: str = ""
    # Until you verify a domain in Resend, only onboarding@resend.dev works, and only to your own Resend account email.
    resend_from: str = "Forge <onboarding@resend.dev>"

    mpesa_env: str = "sandbox"
    mpesa_consumer_key: str = ""
    mpesa_consumer_secret: str = ""
    mpesa_shortcode: str = "174379"
    # Public Daraja sandbox passkey for shortcode 174379 (published in the Daraja docs). Production needs your own.
    mpesa_passkey: str = "bfb279f9aa9bdbcf158e97dd71a467cd2e0c893059b10f78e6b72ada1ed2c919"
    # PayHero (payhero.co.ke): used automatically when Daraja is down or not configured.
    payhero_username: str = ""
    payhero_password: str = ""
    payhero_channel_id: int = 0
    public_base_url: str = ""
    mpesa_callback_secret: str = ""

    @property
    def payhero_enabled(self) -> bool:
        return all([self.payhero_username, self.payhero_password, self.payhero_channel_id, self.base_url, self.callback_secret])

    @property
    def stk_enabled(self) -> bool:
        return self.mpesa_enabled or self.payhero_enabled

    @property
    def email_enabled(self) -> bool:
        return bool(self.resend_api_key)

    @property
    def base_url(self) -> str:
        # Render injects RENDER_EXTERNAL_URL, so PUBLIC_BASE_URL is only an override.
        return (self.public_base_url or os.environ.get("RENDER_EXTERNAL_URL", "")).rstrip("/")

    @property
    def callback_secret(self) -> str:
        # Derived from the service role key so it needs no env var of its own.
        if self.mpesa_callback_secret:
            return self.mpesa_callback_secret
        if not self.supabase_service_role_key:
            return ""
        return hmac.new(self.supabase_service_role_key.encode(), b"forge-mpesa-callback", hashlib.sha256).hexdigest()[:40]

    @property
    def mpesa_enabled(self) -> bool:
        return all(
            [self.mpesa_consumer_key, self.mpesa_consumer_secret, self.mpesa_passkey, self.base_url, self.callback_secret]
        )

    @property
    def mpesa_base(self) -> str:
        return "https://api.safaricom.co.ke" if self.mpesa_env == "production" else "https://sandbox.safaricom.co.ke"

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
