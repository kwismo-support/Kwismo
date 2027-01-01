import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

_DEV_ENVS = {"development", "dev", "test", ""}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"

    db_type: str = "sqlite"
    database_url: str = "file:./dev.db"

    jwt_secret: str = "changeme"
    jwt_access_expire_min: int = 480
    jwt_refresh_expire_days: int = 7
    jwt_reset_expire_min: int = 30

    field_encryption_key: str = "changeme-generate-with-Fernet.generate_key()"

    ai_service_url: str = "http://localhost:8001"
    ai_service_timeout_seconds: float = 5.0

    otp_expire_min: int = 5

    cors_origins: str = "http://localhost:5173,http://localhost:3000,https://kwismo.com,https://www.kwismo.com,https://app.kwismo.com,https://kwismo-web.vercel.app,https://kwismo-landing.vercel.app"
    frontend_url: str = "https://kwismo.com"
    allowed_hosts: str = "*"
    redis_url: str = "redis://localhost:6379"

    rate_limit_storage_uri: str = "memory://"
    rate_limit_default: str = "100/minute"
    rate_limit_auth: str = "10/minute"
    rate_limit_otp: str = "5/minute"

    max_request_body_mb: int = 5

    upload_dir: str = "./storage/uploads"
    max_upload_size_mb: int = 20
    allowed_image_extensions: str = "jpg,jpeg,png,webp"
    allowed_video_extensions: str = "mp4,mov,webm"

    brevo_api_key: str = ""
    brevo_smtp_host: str = "smtp-relay.brevo.com"
    brevo_smtp_port: int = 587
    brevo_smtp_user: str = ""
    brevo_smtp_key: str = ""

    # Optionnel : reformulation FR/EN des brouillons d'actualite par un modele Claude.
    anthropic_api_key: str = ""
    news_ai_model: str = "claude-haiku-5-5"

    # Achats integres (Play Store / App Store). Identifiants de l'appli et compte de service Google Play
    # (JSON complet, en variable d'environnement serveur : jamais dans le depot).
    store_bundle_ids: str = "com.kwismo.mobile"
    google_play_service_account_json: str = ""

    resend_api_key: str = ""
    email_from: str = ""

    firebase_project_id: str = ""
    firebase_api_key: str = ""
    firebase_credentials_json: str = ""
    firebase_credentials_path: str = ""

    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_verify_service_sid: str = ""

    @property
    def is_dev(self) -> bool:
        return self.app_env.lower() in _DEV_ENVS

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def allowed_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    @property
    def allowed_image_extensions_list(self) -> list[str]:
        return [e.strip().lower() for e in self.allowed_image_extensions.split(",") if e.strip()]

    @property
    def allowed_video_extensions_list(self) -> list[str]:
        return [e.strip().lower() for e in self.allowed_video_extensions.split(",") if e.strip()]

    def validate_secrets(self) -> None:
        if self.is_dev:
            return
        errors = []
        if self.jwt_secret == "changeme":
            errors.append("JWT_SECRET est 'changeme' — generez un secret fort.")
        if self.field_encryption_key.startswith("changeme"):
            errors.append("FIELD_ENCRYPTION_KEY est la valeur par defaut — generez une cle Fernet.")
        if self.rate_limit_storage_uri == "memory://" and self.allowed_hosts != "*":
            errors.append(
                "RATE_LIMIT_STORAGE_URI='memory://' en prod multi-workers — "
                "passez a une URL Redis."
            )
        if errors:
            raise RuntimeError(
                "ERREUR DE CONFIGURATION — ne peut pas demarrer :\n" + "\n".join(f"  • {e}" for e in errors)
            )


@lru_cache
def get_settings() -> Settings:
    return Settings()
