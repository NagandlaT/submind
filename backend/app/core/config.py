from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    DATABASE_URL: str = "postgresql://submind:submind_dev_password@localhost:5432/submind"
    APP_ENV: str = "development"
    SECRET_KEY: str = "dev-secret-change-me"
    ALLOWED_ORIGINS: str = "http://localhost:3000"
    FRONTEND_URL: str = "http://localhost:3000"

    # Session cookie / JWT
    SESSION_COOKIE_NAME: str = "submind_session"
    SESSION_TTL_MINUTES: int = 60 * 24 * 7
    COOKIE_SECURE: bool = False

    # Google OAuth + Gmail
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/auth/google/callback"
    GMAIL_SCAN_DAYS: int = 365
    GMAIL_MAX_MESSAGES: int = 300

    # OpenAI (optional: without a key, the rule-based detector is used)
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"

    # Demo mode: lets anyone try the app with sample emails, no Google account needed
    DEMO_MODE: bool = True

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip()]

    @property
    def google_enabled(self) -> bool:
        return bool(self.GOOGLE_CLIENT_ID and self.GOOGLE_CLIENT_SECRET)

    @property
    def ai_enabled(self) -> bool:
        return bool(self.OPENAI_API_KEY)


settings = Settings()
