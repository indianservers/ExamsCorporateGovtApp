import logging
logger = logging.getLogger("mcq.email")

class DevelopmentEmailService:
    outbox: dict[str, str] = {}

    @classmethod
    async def send_password_reset(cls, email: str, reset_url: str, raw_token: str) -> None:
        cls.outbox[email] = raw_token
        logger.info("Development password-reset link for %s: %s", email, reset_url)
