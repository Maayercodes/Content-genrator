from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from typing import Optional, Dict, Any
from datetime import datetime
import uuid

from database import get_db
from models.models import User, EmailLog
from middleware.auth import get_current_user
from services.email.email_service import send_email, get_email_provider
from services.email.smtp_provider import SMTPEmailProvider, get_active_smtp_config
from services.email.resend_provider import ResendEmailProvider

router = APIRouter(prefix="/admin/emails", tags=["admin-emails"])


def verify_admin_access(user: User):
    if not user or user.role not in ("admin", "support_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privilege required"
        )


def verify_admin_write_access(user: User):
    if not user or user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Full Administrator write privilege required"
        )


def _active_provider_info() -> Dict[str, Any]:
    provider = get_email_provider()
    cfg = get_active_smtp_config()
    if isinstance(provider, SMTPEmailProvider):
        p_name = "smtp"
        is_configured = bool(cfg.get("host"))
    elif isinstance(provider, ResendEmailProvider):
        p_name = "resend"
        is_configured = bool(cfg.get("resend_api_key"))
    else:
        p_name = "dev"
        is_configured = True
    return {
        "active_provider": p_name,
        "dev_mode": p_name == "dev",
        "is_configured": is_configured,
        "from_email": cfg.get("from_email"),
        "smtp_host": cfg.get("host") if p_name == "smtp" else None,
    }


@router.get("")
def list_captured_emails(
    recipient: Optional[str] = None,
    template: Optional[str] = None,
    status_filter: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    List all transactional & administrative email logs (sent, failed, captured) with filters and status counts.
    Admin only.
    """
    verify_admin_access(user)

    status_counts = {
        "all": db.query(EmailLog).count(),
        "sent": db.query(EmailLog).filter(EmailLog.status == "sent").count(),
        "failed": db.query(EmailLog).filter(EmailLog.status == "failed").count(),
        "captured": db.query(EmailLog).filter(EmailLog.status == "captured (dev)").count(),
    }

    query = db.query(EmailLog)
    if recipient and recipient.strip():
        query = query.filter(EmailLog.recipient.ilike(f"%{recipient.strip()}%"))
    if template and template != "all":
        query = query.filter(EmailLog.template == template)
    if status_filter and status_filter != "all":
        query = query.filter(EmailLog.status == status_filter)

    total = query.count()
    logs = query.order_by(EmailLog.created_at.desc()).offset(offset).limit(limit).all()

    items = []
    for log in logs:
        meta = log.metadata_json if isinstance(log.metadata_json, dict) else {}
        items.append({
            "id": log.id,
            "recipient": log.recipient,
            "subject": log.subject,
            "template": log.template,
            "status": log.status,
            "provider": log.provider,
            "error": meta.get("_delivery_error"),
            "external_id": meta.get("_external_id"),
            "user_id": log.user_id,
            "created_at": log.created_at.isoformat() if log.created_at else None,
            "links_count": len(log.links_json or []) if log.links_json else 0
        })

    p_info = _active_provider_info()
    return {
        "items": items,
        "total": total,
        "limit": limit,
        "offset": offset,
        "status_counts": status_counts,
        **p_info,
    }


@router.get("/{email_id}")
def get_captured_email_detail(
    email_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Get full email log detail including rendered HTML, plain text, parsed links, and any delivery error.
    Admin only.
    """
    verify_admin_access(user)

    log = db.query(EmailLog).filter(EmailLog.id == email_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Email record not found")

    meta = log.metadata_json if isinstance(log.metadata_json, dict) else {}
    return {
        "id": log.id,
        "recipient": log.recipient,
        "subject": log.subject,
        "template": log.template,
        "status": log.status,
        "provider": log.provider,
        "error": meta.get("_delivery_error"),
        "external_id": meta.get("_external_id"),
        "user_id": log.user_id,
        "brand_id": log.brand_id,
        "full_html": log.full_html,
        "plain_text": log.plain_text,
        "links": log.links_json or [],
        "metadata": meta,
        "idempotency_key": log.idempotency_key,
        "created_at": log.created_at.isoformat() if log.created_at else None
    }


class ComposeAdminEmailRequest(BaseModel):
    recipient: str
    subject: str
    message: str
    action_label: Optional[str] = None
    action_url: Optional[str] = None


@router.post("/send")
async def send_custom_admin_email_endpoint(
    req: ComposeAdminEmailRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Compose and dispatch a real outgoing email from the Admin Email section.
    Logs every attempt (both 'sent' and 'failed' with exact diagnostics) in EmailLog.
    """
    verify_admin_write_access(user)

    recipient = (req.recipient or "").strip()
    subject = (req.subject or "").strip()
    message = (req.message or "").strip()

    if not recipient or "@" not in recipient:
        raise HTTPException(status_code=400, detail="A valid recipient email address is required.")
    if not subject:
        raise HTTPException(status_code=400, detail="Email subject is required.")
    if not message:
        raise HTTPException(status_code=400, detail="Email message body is required.")

    target_user = db.query(User).filter(User.email == recipient.lower()).first()

    res = await send_email(
        to=recipient,
        template="custom_admin_email",
        data={
            "subject": subject,
            "title": subject,
            "message": message,
            "action_label": req.action_label,
            "action_url": req.action_url,
            "sent_by_admin": user.email,
        },
        user_id=target_user.id if target_user else None,
        idempotency_key=f"admin_compose_{uuid.uuid4().hex[:10]}",
        db=db,
    )

    if res.get("status") == "failed":
        raise HTTPException(
            status_code=400,
            detail=res.get("error") or "Email delivery failed. Check Email Logs and SMTP Email Config."
        )

    return {
        "success": True,
        "message": (
            f"Email captured in Dev Outbox for {recipient}."
            if res.get("status") == "captured (dev)"
            else f"Email sent successfully to {recipient}!"
        ),
        "result": res,
    }


@router.post("/{email_id}/retry")
async def retry_failed_email_endpoint(
    email_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Re-attempt delivery of a previously failed (or dev-captured) email using the active email provider.
    Updates the existing log record or records the fresh delivery status.
    """
    verify_admin_write_access(user)

    log = db.query(EmailLog).filter(EmailLog.id == email_id).first()
    if not log:
        raise HTTPException(status_code=404, detail="Email record not found")

    provider = get_email_provider()
    if isinstance(provider, SMTPEmailProvider):
        p_name = "smtp"
    elif isinstance(provider, ResendEmailProvider):
        p_name = "resend"
    else:
        p_name = "dev"

    result = await provider.send(
        recipient=log.recipient,
        subject=log.subject,
        template=log.template,
        full_html=log.full_html,
        plain_text=log.plain_text or "",
        metadata=log.metadata_json if isinstance(log.metadata_json, dict) else {},
    )

    log.status = result.get("status", "failed")
    log.provider = p_name
    meta = dict(log.metadata_json) if isinstance(log.metadata_json, dict) else {}
    if result.get("error"):
        meta["_delivery_error"] = str(result["error"])
    else:
        meta.pop("_delivery_error", None)
    if result.get("external_id"):
        meta["_external_id"] = str(result["external_id"])
    meta["_last_retried_at"] = datetime.utcnow().isoformat()
    log.metadata_json = meta
    db.commit()
    db.refresh(log)

    if log.status == "failed":
        raise HTTPException(status_code=400, detail=result.get("error") or "Retry failed.")

    return {
        "success": True,
        "message": f"Email successfully delivered to {log.recipient} via {p_name.upper()}!",
        "status": log.status,
        "provider": log.provider,
    }
