from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    database_url: str = "sqlite:///./uzbridge.db"  # local-only fallback; production must use PostgreSQL
    app_mode: str = "demo"
    pdf_storage_path: str = "./storage/pdfs"
    attachments_storage_path: str = "./storage/attachments"
    max_operator_seats: int = 1
    ai_confidence_threshold: float = 0.65
    operator_extension: str = "1001"
    asterisk_ari_url: str = ""
    asterisk_ari_user: str = ""
    asterisk_ari_password: str = ""
    jwt_secret: str = "change-this-demo-secret-before-production"
    passport_encryption_key: str = ""
    oneid_registry_path: Path = Path(__file__).resolve().parents[3] / "UzBridge-RAG" / "mock_oneid_50_citizens_AD.json"
    oneid_previous_registry_path: Path | None = Path(__file__).resolve().parents[3] / "UzBridge-RAG" / "mock_oneid_50_citizens(1).json"
    ai_provider: str = "demo"  # demo | ollama | openai_compatible | unsloth | qwen
    ai_api_base_url: str = ""
    ai_api_key: str = ""
    ai_model_name: str = "qwen2.5-7b-instruct"
    edo_ijro_api_url: str = ""
    edo_ijro_api_token: str = ""
    cabinet_pm2_api_url: str = ""
    cabinet_pm2_api_token: str = ""
    max_attachment_size_mb: int = 10

    @property
    def pdf_dir(self) -> Path:
        path = Path(self.pdf_storage_path)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def attachments_dir(self) -> Path:
        path = Path(self.attachments_storage_path)
        path.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
