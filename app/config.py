from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./posts.db"
    dry_run: bool = True
    default_provider: str = "onepost_rapidapi"

    rapidapi_key: str = ""
    rapidapi_host: str = "onepost.p.rapidapi.com"
    onepost_endpoint_url: str = "https://onepost.p.rapidapi.com/publish"
    onepost_page_id: str = ""

    meta_page_id: str = ""
    meta_page_access_token: str = ""
    meta_graph_version: str = "v21.0"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
