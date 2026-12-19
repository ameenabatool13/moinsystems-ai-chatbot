import smtplib
import time
from abc import ABC, abstractmethod
from email.message import EmailMessage

from app.core.config import get_settings
from app.email.templates import sanitize_header


class EmailProviderError(Exception):
    def __init__(self, transient: bool = False, safe_message: str = "Email delivery failed.") -> None:
        super().__init__(safe_message)
        self.transient = transient


class EmailProvider(ABC):
    @abstractmethod
    def send(self, recipient: str, subject: str, text: str, html: str) -> str:
        raise NotImplementedError


class FakeEmailProvider(EmailProvider):
    def __init__(self, fail_attempts: int = 0) -> None:
        self.fail_attempts = fail_attempts
        self.sent_count = 0

    def send(self, recipient: str, subject: str, text: str, html: str) -> str:
        if self.sent_count < self.fail_attempts:
            self.sent_count += 1
            raise EmailProviderError(transient=True)
        self.sent_count += 1
        return f"fake-{self.sent_count}"


class SMTPEmailProvider(EmailProvider):
    def send(self, recipient: str, subject: str, text: str, html: str) -> str:
        settings = get_settings()
        recipient = sanitize_header(recipient, 320)
        subject = sanitize_header(subject)
        message = EmailMessage()
        message["From"] = sanitize_header(settings.smtp_from, 320)
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(text)
        message.add_alternative(html, subtype="html")
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds) as smtp:
                if settings.smtp_use_tls:
                    smtp.starttls()
                if settings.smtp_username:
                    smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(message)
                return getattr(smtp, "lastreply", "smtp-sent")
        except (smtplib.SMTPServerDisconnected, smtplib.SMTPConnectError, TimeoutError, ConnectionError, smtplib.SMTPResponseException) as exc:
            code = getattr(exc, "smtp_code", None)
            transient = code in {None, 429} or (isinstance(code, int) and 500 <= code <= 599)
            raise EmailProviderError(transient=transient) from None
        except (smtplib.SMTPAuthenticationError, smtplib.SMTPSenderRefused, smtplib.SMTPRecipientsRefused):
            raise EmailProviderError(transient=False) from None


def get_email_provider() -> EmailProvider:
    return FakeEmailProvider() if get_settings().email_provider == "fake" else SMTPEmailProvider()


def send_with_retry(provider: EmailProvider, recipient: str, subject: str, text: str, html: str) -> str:
    settings = get_settings()
    last_error = None
    for attempt in range(settings.email_max_retries + 1):
        try:
            return provider.send(recipient, subject, text, html)
        except EmailProviderError as exc:
            last_error = exc
            if not exc.transient or attempt >= settings.email_max_retries:
                raise
            time.sleep(min(2**attempt, 8))
    raise last_error or EmailProviderError()
