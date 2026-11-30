from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"
    database_url: str = "sqlite:///./posts.db"
    dry_run: bool = True
    default_provider: str = "onepost_rapidapi"

    # مصادقة الإدارة: حماية عمليات الكتابة (إنشاء/اعتماد/رفض/نشر).
    # بدون قيمة مضبوطة تُرفض عمليات الكتابة برمز 503 (آمن افتراضياً).
    admin_token: str = ""

    # إعدادات OnePost عبر RapidAPI
    # المسار الموثّق: GET authorized_pages → POST posts → POST posts/{id}/publish
    rapidapi_key: str = ""
    rapidapi_host: str = "onepost1.p.rapidapi.com"
    onepost_api_base: str = "https://onepost1.p.rapidapi.com/api/v1"
    onepost_secret_key: str = ""
    onepost_page_id: str = ""

    # بيانات تطبيق Meta اللازمة لإنشاء Providers::Facebook عبر OnePost.
    onepost_facebook_app_id: str = ""
    onepost_facebook_app_secret: str = ""

    # إعدادات Meta Pages API الرسمية
    meta_page_id: str = ""
    meta_page_access_token: str = ""
    meta_graph_version: str = "v21.0"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def auth_enabled(self) -> bool:
        return bool(self.admin_token.strip())


settings = Settings()
