from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql://user:password@localhost:5432/benefit_illustration"

    # JWT
    SECRET_KEY: str = "change-me-in-production-must-be-long"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # Field-level encryption (Fernet key)
    FIELD_ENCRYPTION_KEY: str = "change-me-generate-with-fernet"

    # App
    APP_ENV: str = "development"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


settings = Settings()
