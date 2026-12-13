import os
import socket
import smtplib
import asyncio
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import make_msgid, formatdate
from typing import Dict, Any, Optional

from services.email.base import EmailProvider

logger = logging.getLogger("email.smtp")

AUTHENTICATED_PUBLIC_RELAYS = (
    "smtp.gmail.com",
    "smtp.googlemail.com",
    "smtp.office365.com",
    "smtp-mail.outlook.com",
    "smtp.zoho.com",
    "smtp.sendgrid.net",
    "smtp.mailgun.org",
    "email-smtp.",
)


def get_active_smtp_config() -> Dict[str, Any]:
    """
    Fetch active email / SMTP / Resend configuration from database SystemSetting,
    falling back to environment variables.
    """
    from database import SessionLocal
    from models.models import SystemSetting

    config: Dict[str, Any] = {
        "provider": os.getenv("EMAIL_PROVIDER", "smtp").strip().lower() or "smtp",
        "host": os.getenv("SMTP_HOST", "smtp.gmail.com").strip(),
        "port": int(os.getenv("SMTP_PORT", "587")),
        "user": os.getenv("SMTP_USER", "").strip(),
        "password": os.getenv("SMTP_PASSWORD", "").strip(),
        "resend_api_key": os.getenv("EMAIL_API_KEY", "").strip(),
        "from_email": os.getenv("SMTP_FROM_EMAIL", os.getenv("EMAIL_FROM", "notifications@brandflux.ai")).strip(),
        "from_name": os.getenv("SMTP_FROM_NAME", os.getenv("EMAIL_FROM_NAME", "Brandflux")).strip(),
        "use_tls": os.getenv("SMTP_USE_TLS", "true").strip().lower() in ("true", "1", "yes"),
        "use_ssl": os.getenv("SMTP_USE_SSL", "false").strip().lower() in ("true", "1", "yes"),
        "admin_notification_email": os.getenv("ADMIN_NOTIFICATION_EMAIL", "info@tntinnov.com").strip(),
    }

    db = None
    try:
        db = SessionLocal()
        p_setting = db.query(SystemSetting).filter(SystemSetting.key == "email_provider").first()
        if p_setting and p_setting.value:
            p_val = str(p_setting.value).strip().lower()
            if p_val in ("smtp", "resend", "dev"):
                config["provider"] = p_val

        setting = db.query(SystemSetting).filter(SystemSetting.key == "smtp_settings").first()
        if setting and isinstance(setting.value, dict):
            val = setting.value
            if val.get("provider") and not (p_setting and p_setting.value):
                pv = str(val["provider"]).strip().lower()
                if pv in ("smtp", "resend", "dev"):
                    config["provider"] = pv
            if "host" in val and val["host"] is not None:
                config["host"] = str(val["host"]).strip()
            if val.get("port"):
                config["port"] = int(val["port"])
            if "user" in val and val["user"] is not None:
                config["user"] = str(val["user"]).strip()
            if "password" in val and val["password"] is not None:
                config["password"] = str(val["password"]).strip()
            if "resend_api_key" in val and val["resend_api_key"] is not None:
                config["resend_api_key"] = str(val["resend_api_key"]).strip()
            if val.get("from_email"):
                config["from_email"] = str(val["from_email"]).strip()
            if val.get("from_name"):
                config["from_name"] = str(val["from_name"]).strip()
            if "use_tls" in val:
                config["use_tls"] = bool(val["use_tls"])
            if "use_ssl" in val:
                config["use_ssl"] = bool(val["use_ssl"])
            if val.get("admin_notification_email"):
                config["admin_notification_email"] = str(val["admin_notification_email"]).strip()
    except Exception as e:
        logger.warning(f"Could not load smtp_settings from DB: {e}")
    finally:
        if db is not None:
            db.close()

    return config


def _deliver_smtp_sync(
    host: str,
    port: int,
    user: str,
    password: str,
    from_email: str,
    recipient: str,
    raw_message: str,
    use_ssl: bool,
    use_tls: bool,
) -> None:
    if use_ssl or port == 465:
        server = smtplib.SMTP_SSL(host, port, timeout=15)
        try:
            server.ehlo()
            if user and password:
                server.login(user, password)
            server.sendmail(from_email, [recipient], raw_message)
        finally:
            try:
                server.quit()
            except Exception:
                server.close()
    else:
        server = smtplib.SMTP(host, port, timeout=15)
        try:
            server.ehlo()
            if use_tls and server.has_extn("starttls"):
                server.starttls()
                server.ehlo()
            elif use_tls and port == 587:
                server.starttls()
                server.ehlo()
            if user and password:
                server.login(user, password)
            server.sendmail(from_email, [recipient], raw_message)
        finally:
            try:
                server.quit()
            except Exception:
                server.close()


class SMTPEmailProvider(EmailProvider):
    """
    SMTP Email Provider:
    - Sends outgoing transactional emails via standard SMTP server (Gmail, Microsoft 365, cPanel, SES, Postfix, etc.).
    - Runs blocking socket I/O in a worker thread so FastAPI never blocks.
    - Returns structured, actionable error messages when credentials or relay settings are invalid.
    """

    async def send(
        self,
        recipient: str,
        subject: str,
        template: str,
        full_html: str,
        plain_text: str,
        metadata: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        config = get_active_smtp_config()
        host = (config.get("host") or "").strip()
        port = int(config.get("port") or 587)
        user = (config.get("user") or "").strip()
        password = (config.get("password") or "").strip()
        from_email = (config.get("from_email") or user or "notifications@brandflux.ai").strip()
        from_name = (config.get("from_name") or "Brandflux").strip()
        use_ssl = bool(config.get("use_ssl", False))
        use_tls = bool(config.get("use_tls", True))

        if not host:
            err_msg = "SMTP host is not configured. Configure SMTP Host in Admin Portal -> SMTP Email Config."
            logger.warning(err_msg)
            return {
                "status": "failed",
                "provider": "smtp",
                "external_id": None,
                "error": err_msg
            }

        host_lower = host.lower()
        if any(relay in host_lower for relay in AUTHENTICATED_PUBLIC_RELAYS) and (not user or not password):
            err_msg = (
                f"SMTP credentials missing for '{host}'. Enter a valid SMTP Username and Password "
                f"(for Gmail/Google Workspace, use a 16-character Google App Password) in SMTP Email Config."
            )
            logger.warning(err_msg)
            return {
                "status": "failed",
                "provider": "smtp",
                "external_id": None,
                "error": err_msg
            }

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = f"{from_name} <{from_email}>"
        msg["To"] = recipient
        msg["Date"] = formatdate(localtime=True)
        domain_part = from_email.split("@")[1] if "@" in from_email else (host if "." in host else "brandflux.ai")
        msg_id = make_msgid(domain=domain_part)
        msg["Message-ID"] = msg_id

        msg.attach(MIMEText(plain_text or "", "plain", "utf-8"))
        msg.attach(MIMEText(full_html or "", "html", "utf-8"))

        try:
            await asyncio.to_thread(
                _deliver_smtp_sync,
                host,
                port,
                user,
                password,
                from_email,
                recipient,
                msg.as_string(),
                use_ssl,
                use_tls,
            )
            logger.info(f"[EMAIL SENT (SMTP)] To: {recipient} | Template: {template} | MsgID: {msg_id}")
            return {
                "status": "sent",
                "provider": "smtp",
                "external_id": msg_id,
                "error": None
            }
        except smtplib.SMTPAuthenticationError as auth_err:
            raw_detail = auth_err.smtp_error.decode("utf-8", errors="ignore") if isinstance(auth_err.smtp_error, bytes) else str(auth_err)
            hint = ""
            if "gmail" in host_lower or "google" in host_lower:
                hint = (
                    " (Tip: Gmail/Google Workspace rejects regular passwords — enable 2-Step Verification and generate a "
                    "16-character Google App Password, and ensure SMTP Username matches your Gmail/Workspace address.)"
                )
            err_msg = f"SMTP Authentication failed ({auth_err.smtp_code}): {raw_detail}{hint}"
            logger.error(err_msg)
            return {
                "status": "failed",
                "provider": "smtp",
                "external_id": None,
                "error": err_msg
            }
        except (socket.gaierror, TimeoutError, ConnectionRefusedError, OSError) as net_err:
            err_msg = f"Unable to connect to SMTP server {host}:{port} — {net_err}"
            logger.error(err_msg)
            return {
                "status": "failed",
                "provider": "smtp",
                "external_id": None,
                "error": err_msg
            }
        except Exception as e:
            err_msg = f"SMTP delivery error ({host}:{port}): {str(e)}"
            logger.error(err_msg)
            return {
                "status": "failed",
                "provider": "smtp",
                "external_id": None,
                "error": err_msg
            }
