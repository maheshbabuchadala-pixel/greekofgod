"""Outgoing email. Only a development 'console' backend exists; no real provider is wired yet.

Production needs an email provider (SES, SendGrid, etc.) added here, with a verified sender domain.
"""
import logging

from app.core.config import settings

log = logging.getLogger("sarvasathi.notify")


def send_email(to: str, subject: str, body: str) -> None:
    if settings.email_backend == "console":
        # Local development only (validate_for_env forbids this elsewhere). The body contains a one-time link.
        log.info("[DEV EMAIL] to=%s subject=%s\n%s", to, subject, body)
        return
    log.warning("Email not sent: no email provider is configured (subject=%s).", subject)
