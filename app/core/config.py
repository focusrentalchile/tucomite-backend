"""Application settings loaded from environment variables."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration for the FastAPI service."""

    app_name: str = "Tu Comité API"
    api_v1_prefix: str = "/api/v1"
    cors_origins: list[str] = [
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:5174",
        "http://localhost:5174",
        "https://tucomite.cl",
        "https://www.tucomite.cl",
        "https://admin.tucomite.cl",
        "https://tucomite-admin.web.app",
        "https://tucomite-admin.firebaseapp.com",
        "https://tucomite-frontend.web.app",
        "https://tucomite-frontend.firebaseapp.com",
    ]
    database_url: str = "mysql+pymysql://root:@127.0.0.1:3306/tu_comite?charset=utf8mb4"
    session_secret: str = "tu-comite-dev-session-secret-change-me"
    session_https_only: bool = False
    session_same_site: str = "lax"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    public_site_url: str = "https://tucomite.cl"
    api_public_url: str = "https://api.tucomite.cl"
    # Absolute path for blog cover files; empty uses backend/storage/blog-covers.
    blog_cover_dir: str = ""
    contact_notify_emails: str = (
        "ricardo@tucomite.cl,hola@tucomite.cl,javier@tucomite.cl"
    )
    insurance_notify_emails: str = (
        "Focusrentalchile@gmail.com,Javier@tucomite.cl"
    )

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()
