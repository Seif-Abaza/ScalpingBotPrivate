"""SMTP email notification channel."""

from __future__ import annotations

import asyncio
import logging
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from typing import Any

from scalpx.notifications.base import BaseNotifier

log = logging.getLogger("scalpx.notifications.email")


class EmailNotifier(BaseNotifier):
    """Email notifications via SMTP.

    Requires: smtp_host, smtp_port, smtp_user, smtp_password, from_addr, to_addr.
    """

    name = "email"

    def __init__(
        self,
        smtp_host: str,
        smtp_port: int = 587,
        smtp_user: str = "",
        smtp_password: str = "",
        from_addr: str = "",
        to_addr: str = "",
        use_tls: bool = True,
        enabled: bool = True,
    ):
        super().__init__(enabled=enabled)
        self.smtp_host = smtp_host
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_password = smtp_password
        self.from_addr = from_addr
        self.to_addr = to_addr
        self.use_tls = use_tls

    async def send(self, title: str, message: str, level: str = "info", **kwargs: Any) -> bool:
        """Send email notification."""
        if not all([self.smtp_host, self.from_addr, self.to_addr]):
            log.warning("Email: missing configuration")
            return False

        try:
            result = await asyncio.get_event_loop().run_in_executor(
                None, self._send_sync, title, message, level
            )
            return result
        except Exception as e:
            log.error("Email send failed: %s", e)
            return False

    def _send_sync(self, title: str, message: str, level: str) -> bool:
        """Synchronous SMTP send."""
        emoji = self._format_level_emoji(level)
        subject = f"[SCALPX {level.upper()}] {title}"

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = self.from_addr
        msg["To"] = self.to_addr

        # Plain text
        text_body = f"{emoji} {title}\n\n{message}"
        msg.attach(MIMEText(text_body, "plain"))

        # HTML
        html_body = f"""
        <html>
        <body>
            <h2>{emoji} {title}</h2>
            <pre>{message}</pre>
        </body>
        </html>
        """
        msg.attach(MIMEText(html_body, "html"))

        try:
            if self.use_tls:
                server = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=15)
                server.ehlo()
                server.starttls()
            else:
                server = smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=15)

            if self.smtp_user and self.smtp_password:
                server.login(self.smtp_user, self.smtp_password)

            server.sendmail(self.from_addr, self.to_addr, msg.as_string())
            server.quit()
            return True
        except Exception as e:
            log.error("SMTP error: %s", e)
            return False
