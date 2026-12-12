from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Multi-Agent AI Travel Planner"
    app_env: str = "development"
    log_level: str = "INFO"
    database_url: str = "sqlite+aiosqlite:///./travel_planner.db"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    flight_api_key: str = ""
    hotel_api_key: str = ""
    destination_api_key: str = ""
    travel_api_provider: str = "mock"
    amadeus_client_id: str = ""
    amadeus_client_secret: str = ""
    amadeus_base_url: str = "https://test.api.amadeus.com"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
