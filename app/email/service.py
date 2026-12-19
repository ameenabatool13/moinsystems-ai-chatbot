import smtplib
import socket
import ssl
import time
from abc import ABC, abstractmethod
from email.message import EmailMessage
from email.utils import make_msgid

from app.core.config import get_settings
from app.email.templates import sanitize_header


class EmailProviderError(Exception):
    def __init__(
        self,
        transient: bool = False,
        safe_message: str = "Email delivery failed.",
        attempts: int = 1,
    ) -> None:
        super().__init__(safe_message)
        self.transient = transient
        self.attempts = attempts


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
        try:
            settings = get_settings()
            recipient = sanitize_header(recipient, 320)
            subject = sanitize_header(subject)
            message = EmailMessage()
            message["From"] = sanitize_header(settings.smtp_from, 320)
            message["To"] = recipient
            message["Subject"] = subject
            message["Message-ID"] = make_msgid()
            message.set_content(text)
            message.add_alternative(html, subtype="html")
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds) as smtp:
                if settings.smtp_use_tls:
                    smtp.starttls()
                if settings.smtp_username:
                    smtp.login(settings.smtp_username, settings.smtp_password)
                smtp.send_message(message)
                return message["Message-ID"]
        except smtplib.SMTPResponseException as exc:
            code = getattr(exc, "smtp_code", None)
            transient = isinstance(code, int) and 400 <= code <= 499
            raise EmailProviderError(transient=transient) from None
        except (
            smtplib.SMTPServerDisconnected,
            TimeoutError,
            ConnectionError,
            socket.gaierror,
            ssl.SSLError,
        ):
            raise EmailProviderError(transient=True) from None
        except Exception:
            raise EmailProviderError(transient=False) from None


def get_email_provider() -> EmailProvider:
    return FakeEmailProvider() if get_settings().email_provider == "fake" else SMTPEmailProvider()


def send_with_retry(
    provider: EmailProvider,
    recipient: str,
    subject: str,
    text: str,
    html: str,
    *,
    return_attempts: bool = False,
) -> str | tuple[str, int]:
    settings = get_settings()
    retries = max(0, min(settings.email_max_retries, 5))
    for attempt in range(retries + 1):
        try:
            result = provider.send(recipient, subject, text, html)
            return (result, attempt + 1) if return_attempts else result
        except EmailProviderError as exc:
            if not exc.transient or attempt >= retries:
                exc.attempts = attempt + 1
                raise
            time.sleep(min(2**attempt, 8))
        except Exception:
            raise EmailProviderError(transient=False, attempts=attempt + 1) from None
    raise EmailProviderError(transient=False, attempts=retries + 1)
