from pydantic import Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):

    DATABASE_URL: str

    # Signs login tokens. No default: the app must not start with a known key.
    SECRET_KEY: str = Field(min_length=32)

    APP_NAME: str = "Afamilia API"

    # Transactional email (Brevo)
    BREVO_API_KEY: str = ""
    EMAIL_FROM_EMAIL: str = ""

    # Local development only: print OTP codes to the server log
    LOG_OTP_CODES: bool = False

    PAYSTACK_SECRET_KEY: str = ""
    # Given to the app. The app offers no paid plans until both keys are set.
    PAYSTACK_PUBLIC_KEY: str = ""

    # Comma-separated ids of Afamilia staff accounts
    ADMIN_USER_IDS: str = ""

    @property
    def admin_user_ids(self) -> set[int]:
        return {int(i) for i in self.ADMIN_USER_IDS.split(",") if i.strip()}

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
