from typing import Optional

from pydantic_settings import BaseSettings, SettingsConfigDict

WEAK_SECRETS = {"", "change-me", "changeme", "secret", "password"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "local"  # local | staging | production
    cors_origins: str = "http://localhost:5173"
    frontend_url: str = "http://localhost:5173"

    mongodb_uri: str = ""
    mongodb_db: str = "sarvasathi_ai"
    mongodb_timeout_ms: int = 3000

    # Local convenience only: serve built-in demo data when MongoDB is unavailable.
    # Always disabled in production so a DB outage is never hidden behind fake data.
    use_seed_fallback: bool = True

    # --- Auth (Phase 3) ---
    jwt_secret: str = "change-me"
    jwt_issuer: str = "sarvasathi-ai"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    verify_token_hours: int = 24
    reset_token_minutes: int = 30
    max_login_failures: int = 5
    lockout_minutes: int = 15
    cookie_secure: Optional[bool] = None  # None = secure everywhere except APP_ENV=local
    rate_limit_enabled: bool = True
    email_backend: str = "console"  # console (local only) | disabled (no provider wired yet)

    @property
    def fallback_allowed(self) -> bool:
        return self.use_seed_fallback and self.app_env != "production"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def secure_cookies(self) -> bool:
        return self.cookie_secure if self.cookie_secure is not None else self.app_env != "local"

    def validate_for_env(self) -> None:
        """Refuse to start outside local with unsafe auth settings."""
        if self.app_env == "local":
            return
        problems = []
        if self.jwt_secret in WEAK_SECRETS or len(self.jwt_secret) < 32:
            problems.append("JWT_SECRET must be a random string of at least 32 characters")
        if self.email_backend == "console":
            problems.append("EMAIL_BACKEND=console is for local development only")
        if problems:
            raise RuntimeError("Unsafe configuration: " + "; ".join(problems))


settings = Settings()
