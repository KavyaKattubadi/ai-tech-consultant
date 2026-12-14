from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-5"
    database_path: str = "data/knowledge.db"
    sitemap_url: str = "https://support.brilliantdirectories.com/support/sitemap.xml"
    user_agent: str = "AitechConsultantResearchBot/1.0 (contact: replace-with-your-email@example.com)"
    crawl_delay_seconds: float = 1.5
    max_pages_per_run: int = 500
    scheduler_enabled: bool = True
    knowledge_api_url: str = "http://localhost:8001"

settings = Settings()
