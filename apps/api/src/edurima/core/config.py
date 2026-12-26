"""Application settings, read only from environment variables (12-factor).

Every configurable value lives here so that moving between local, staging,
production or another cloud is a configuration change, never a code change.
See ``.env.example`` at the repository root for the documented variables.
"""

from functools import lru_cache
from typing import Literal
from uuid import UUID

from pydantic import Field, PostgresDsn, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# The tenant that represents Edurima itself. Until multi-tenancy (#37) resolves
# tenants by domain, every request belongs to this tenant.
DEFAULT_TENANT_ID = UUID("00000000-0000-7000-8000-000000000001")
# Development-only MFA key ("dev-only-mfa-key-0123456789abcde"); production refuses it.
_DEV_MFA_KEY = "ZGV2LW9ubHktbWZhLWtleS0wMTIzNDU2Nzg5YWJjZGU="


class Settings(BaseSettings):
    """Typed configuration for the API.

    Values come from environment variables (case-insensitive). Required values
    without defaults make the app fail fast at startup with a clear error.
    """

    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False)

    # --- General ----------------------------------------------------------------
    edurima_env: Literal["local", "test", "staging", "prod"] = "local"
    service_name: str = "edurima-api"
    log_level: str = "INFO"
    # When true, logs are rendered for humans instead of JSON (local only).
    log_pretty: bool = False

    # --- Database ---------------------------------------------------------------
    # Primary (read/write) database. In Kubernetes this points at PgBouncer.
    database_url: PostgresDsn = Field(
        default=PostgresDsn("postgresql+asyncpg://edurima:edurima-dev-only@localhost:5432/edurima")
    )
    # Optional read replica; when unset, reads use the primary.
    database_read_url: PostgresDsn | None = None
    # Direct connection to the primary for Alembic (#136). In Kubernetes the app
    # goes through PgBouncer in transaction mode; migrations connect straight to
    # Postgres so long DDL and session settings never depend on the pooler.
    # When unset, migrations use DATABASE_URL (local development).
    migration_database_url: PostgresDsn | None = None
    # Small pools per pod: many pods share connections through PgBouncer.
    db_pool_size: int = 5
    db_max_overflow: int = 5
    db_echo: bool = False

    # --- Cache / rate limiting -------------------------------------------------
    # Valkey/Redis URL. When unset, an in-process memory store is used: fine for
    # tests and a single local process, NOT for production (limits wouldn't be
    # shared across replicas), so production refuses to start without it.
    redis_url: str | None = None

    # --- Email -----------------------------------------------------------------
    # SMTP relay (Mailpit locally, Brevo in production). "memory" = don't send,
    # keep messages in-process (tests).
    mail_backend: Literal["smtp", "memory"] = "smtp"
    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    # STARTTLS on submission port 587 in production; off for local Mailpit.
    smtp_starttls: bool = False
    mail_from: str = "Edurima <no-reply@edurima.com>"
    # Emails that can wait (invitations, weekly reports) sent in one day (UTC); the
    # rest follow on the next days, so they never use up the relay's daily limit that
    # receipts and password links need too (#414). 0: no limit.
    mail_waiting_per_day: int = Field(default=0, ge=0)

    # Our own inbox: payments to confirm and the morning email (#464), requests and
    # questions (#32), and its language. Unset: no email, all only in the admin panel.
    team_email: str | None = None
    team_locale: Literal["en", "ar"] = "ar"

    # --- Web app ---------------------------------------------------------------
    # Public URL of the web app, used to build links in emails.
    web_base_url: str = "http://localhost:3000"
    # Browser origins allowed to call the API with cookies (strict allow-list).
    cors_origins: list[str] = ["http://localhost:3000"]

    # --- Auth ------------------------------------------------------------------
    # Secret for signing access tokens (HS256). Must be long and random in production.
    jwt_secret: SecretStr = SecretStr("dev-only-insecure-jwt-secret-change-me-0123456789")
    access_token_minutes: int = 15
    # AES-256 key (32 bytes, URL-safe base64) that encrypts TOTP secrets at rest (#149).
    # Generate one: python -c "import secrets;print(secrets.token_urlsafe(32))"
    mfa_encryption_key: SecretStr = SecretStr(_DEV_MFA_KEY)
    refresh_token_days: int = 30
    # Admins and instructors log in again after this many hours, counted from the
    # login, however active they are (OWASP ASVS 3.3.2 L2, #252). Students keep
    # the sliding ``refresh_token_days``.
    staff_session_hours: int = 12
    # Students may be signed in on this many devices at once (#168): account
    # sharing is the commonest piracy route. Staff are not limited.
    max_devices: int = 2
    # Log an account-sharing alert when one student's sessions used this many
    # different IP addresses, or countries, in the last 24 hours (#168).
    sharing_alert_ips: int = 6
    sharing_alert_countries: int = 3
    # Retention (#159, see docs/security/privacy.md). Sign-in records (IP,
    # browser, country) are security logs: kept 12 months after they end.
    retention_sign_in_days: int = 365
    # Consulting and training requests (#32): kept one year.
    retention_leads_days: int = 365
    # Attempts to record paid videos (#169): kept one year.
    retention_capture_days: int = 365
    # Sent events and finished jobs carry email addresses: kept 30 days.
    retention_queue_days: int = 30
    # Under this age a student's account needs a guardian's agreement (#373). Egypt's data
    # law asks for it under 15; have a lawyer confirm before changing it.
    guardian_consent_age: int = Field(default=15, ge=13, le=18)
    # Cookies are Secure (HTTPS-only) everywhere except local/test over plain HTTP.
    cookie_secure: bool = True
    cookie_domain: str | None = None
    # Behind Cloudflare, trust CF-Connecting-IP for the client IP (rate limits).
    trust_proxy_headers: bool = False
    # Reject passwords found in known breaches (Have I Been Pwned, k-anonymity).
    hibp_enabled: bool = True

    # Sign in with Google (#82): on when both the id and the secret are set.
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    # This API's own callback, registered letter for letter in the Google console.
    google_redirect_uri: str = "http://localhost:8000/auth/google/callback"

    # --- Billing -----------------------------------------------------------------
    # InstaPay address students transfer to (shown on the payment instructions).
    # This default is an example: production sells nothing by InstaPay until it is set.
    instapay_handle: str = "edurima@instapay"
    # How long a pending order holds a seat. InstaPay needs time for a manual check.
    instapay_hold_hours: int = 48
    card_hold_minutes: int = 15
    # Hours before an unpaid order expires when its payer gets one reminder (#445).
    # Holds shorter than twice this get none. 0 turns reminders off.
    order_reminder_hours: int = Field(default=12, ge=0)
    # Paymob, cards and wallets (#101): on when the keys and at least one
    # integration id are set. The test or live mode follows the keys.
    paymob_secret_key: SecretStr | None = None
    paymob_public_key: str | None = None
    # Signs Paymob's webhook calls (#102); not the same value as the secret key.
    paymob_hmac_secret: SecretStr | None = None
    # Asks Paymob about payments whose webhook was lost (#103); a third value.
    paymob_api_key: SecretStr | None = None
    # Integration ids from the Paymob dashboard, as JSON: [123, 456].
    paymob_integration_ids: list[int] = []
    paymob_api_url: str = "https://accept.paymob.com"
    paymob_checkout_url: str = "https://eg.checkout.paymob.com/"
    # This API's webhook address, which Paymob calls after every payment (#102).
    paymob_notification_url: str = "http://localhost:8000/webhooks/paymob"
    # How long a freed seat is held for the next student on a cohort's waitlist.
    waitlist_offer_hours: int = 24

    # --- Live sessions (self-hosted Jitsi with JWT auth) ------------------------
    jitsi_domain: str = "meet.edurima.com"
    jitsi_app_id: str = "edurima"
    # Shared with the Jitsi server (prosody token auth); a sealed secret in production.
    jitsi_app_secret: SecretStr = SecretStr("dev-only-jitsi-secret-change-me-0123456789")
    # Bearer token the Jitsi server's event_sync module sends with join/leave
    # events (#176); a sealed secret in production, different from the JWT secret.
    jitsi_webhook_secret: SecretStr = SecretStr("dev-only-jitsi-webhook-secret-0123456789")
    # Students may join this long before the start.
    join_opens_minutes_before: int = 15
    # Safety cap if an instructor forgets to end a session.
    join_hard_close_hours_after_end: int = 12

    # --- Object storage (S3 API: R2 in production, MinIO locally) ---------------
    # "memory" keeps objects in-process (tests and runs without MinIO).
    storage_backend: Literal["s3", "memory"] = "s3"
    # Endpoint the API calls. Presigned URLs point here too, unless
    # S3_PUBLIC_ENDPOINT_URL is set.
    # R2: https://<account>.r2.cloudflarestorage.com. AWS S3: leave unset.
    s3_endpoint_url: str | None = "http://localhost:9000"
    # Host the browser uses, when it differs from the API's (e.g. the API in
    # docker compose reaches http://minio:9000). Presigned URLs are signed for it.
    s3_public_endpoint_url: str | None = None
    # R2 accepts "auto" or "us-east-1"; MinIO expects "us-east-1".
    s3_region: str = "us-east-1"
    # Private bucket: no public access, reads only through presigned URLs.
    s3_bucket: str = "edurima-private"
    s3_access_key_id: str = "edurima"
    s3_secret_access_key: SecretStr = SecretStr("dev-only-minio-secret")
    # Lifetime of a playback URL. Never tied to the video length: the player
    # renews it silently in the background (docs/architecture/security.md).
    media_url_ttl_seconds: int = Field(default=300, ge=30, le=3600)
    # Lifetime of an admin upload URL (large files over slow links need time).
    recording_upload_ttl_seconds: int = Field(default=3 * 3600, ge=60, le=12 * 3600)
    # Largest recording accepted (checked when the upload is confirmed).
    recording_max_bytes: int = 10 * 1024**3

    # --- Course videos (#13) ------------------------------------------------------
    # Largest source file; it is uploaded in parts of 64 MiB.
    video_max_bytes: int = 20 * 1024**3
    # Largest file attached to a lesson (slides, code) (#15).
    attachment_max_bytes: int = 100 * 1024**2
    # An upload nobody finished is dropped after this many hours.
    video_upload_expiry_hours: int = Field(default=48, ge=1)
    # Where the transcoder keeps the source and its output while it works, and
    # how many CPU threads it may use (0: ffmpeg decides).
    transcode_dir: str | None = None
    transcode_threads: int = Field(default=0, ge=0)
    # Give every viewer their own invisible mix of segments (#165). Twice the
    # encoding time and storage; only for videos processed while it is on.
    watermark_enabled: bool = False

    # --- Payment proofs and antivirus (#152) ------------------------------------
    # Largest screenshot a student may upload, and how long it is kept.
    payment_proof_max_bytes: int = 8 * 1024**2
    payment_proof_retention_days: int = Field(default=90, ge=1)
    # Largest image in a community post (#357). ClamAV reads at most 10 MB.
    community_image_max_bytes: int = Field(default=8 * 1024**2, le=10_000_000)
    # "clamd" asks a ClamAV service. "test-string" detects only the EICAR test
    # file: for development and tests, refused in production.
    antivirus_backend: Literal["clamd", "test-string"] = "test-string"
    clamd_host: str = "localhost"
    clamd_port: int = 3310

    # --- Tenancy ----------------------------------------------------------------
    default_tenant_id: UUID = DEFAULT_TENANT_ID

    # --- Observability ----------------------------------------------------------
    # OTLP/HTTP endpoint for traces (e.g. http://otel-collector:4318). Tracing is
    # disabled when unset, so local runs need no collector.
    otel_exporter_otlp_endpoint: str | None = None
    # Port of a separate, internal-only /metrics listener (#116). 0 serves
    # /metrics on the main app instead (local runs and tests). In Kubernetes it
    # is 9100: the Ingress only reaches the main port, so metrics are never
    # public, and a NetworkPolicy lets only Prometheus scrape them.
    metrics_port: int = Field(default=0, ge=0, le=65535)

    @model_validator(mode="after")
    def _require_shared_stores_in_production(self) -> "Settings":
        """Fail fast if production would run with per-process state."""
        if self.edurima_env == "prod" and not self.redis_url:
            raise ValueError("REDIS_URL is required in production")
        # Never run production with the development signing secret or insecure cookies.
        if self.edurima_env == "prod":
            secret = self.jwt_secret.get_secret_value()
            if len(secret) < 32 or secret.startswith("dev-only"):
                raise ValueError("JWT_SECRET must be a strong random value in production")
            if self.mfa_encryption_key.get_secret_value() == _DEV_MFA_KEY:
                raise ValueError("MFA_ENCRYPTION_KEY must be set in production")
            if self.jitsi_app_secret.get_secret_value().startswith("dev-only"):
                raise ValueError("JITSI_APP_SECRET must be set in production")
            if self.jitsi_webhook_secret.get_secret_value().startswith("dev-only"):
                raise ValueError("JITSI_WEBHOOK_SECRET must be set in production")
            if self.storage_backend != "s3":
                raise ValueError("STORAGE_BACKEND must be s3 in production")
            if self.antivirus_backend != "clamd":
                raise ValueError("ANTIVIRUS_BACKEND must be clamd in production")
            if self.s3_secret_access_key.get_secret_value().startswith("dev-only"):
                raise ValueError("S3_SECRET_ACCESS_KEY must be set in production")
            if not self.cookie_secure:
                raise ValueError("COOKIE_SECURE must be true in production")
            if self.google_enabled and not self.google_redirect_uri.startswith("https://"):
                raise ValueError("GOOGLE_REDIRECT_URI must be https:// in production")
            if self.paymob_enabled and self.paymob_secret_key:
                # A test key in production would hand out courses for test cards.
                if "test" in self.paymob_secret_key.get_secret_value().lower():
                    raise ValueError("PAYMOB_SECRET_KEY must be a live key in production")
                if not self.paymob_notification_url.startswith("https://"):
                    raise ValueError("PAYMOB_NOTIFICATION_URL must be https:// in production")
            # The CORS allow-list must name exact HTTPS origins, never a wildcard.
            if any(o == "*" or not o.startswith("https://") for o in self.cors_origins):
                raise ValueError("CORS_ORIGINS must list exact https:// origins in production")
        # Staging signs tokens as its own issuer, for its own Jitsi (#301).
        if self.edurima_env == "staging" and self.jitsi_app_id == "edurima":
            raise ValueError("JITSI_APP_ID must not be the production one in staging")
        return self

    @property
    def google_enabled(self) -> bool:
        """True when sign-in with Google is configured (#82)."""
        return bool(
            self.google_client_id
            and self.google_client_secret
            and self.google_client_secret.get_secret_value()
        )

    @property
    def instapay_enabled(self) -> bool:
        """True when students can pay by InstaPay.

        In production the address must be set on purpose: with the example one,
        students would transfer real money to somebody else.
        """
        if self.is_production and "instapay_handle" not in self.model_fields_set:
            return False
        return bool(self.instapay_handle.strip())

    @property
    def paymob_enabled(self) -> bool:
        """True when payments through Paymob are configured (#101)."""
        return bool(
            self.paymob_secret_key
            and self.paymob_secret_key.get_secret_value()
            and self.paymob_public_key
            and self.paymob_hmac_secret
            and self.paymob_hmac_secret.get_secret_value()
            and self.paymob_api_key
            and self.paymob_api_key.get_secret_value()
            and self.paymob_integration_ids
        )

    @property
    def is_production(self) -> bool:
        """True in the production environment."""
        return self.edurima_env == "prod"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings (read once, then cached)."""
    return Settings()
