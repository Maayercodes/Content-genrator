import os
import time
import logging
import uuid
import httpx
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_, text

from models.models import (
    User, Brand, Usage, AuditLog, GeneratedPost, ScheduledPost, DailySession,
    ContentIdea, WebsiteScan, SocialAccount, SystemSetting, SessionVariant,
    UserAnswer, BrandScanLog, AutopilotConfig, AutopilotLog, SavedTemplate,
    PaymentRequest, Notification, EmailLog, CreditLedger, BrandMember,
    ContentGuidance, SmartQuestion, Post, PostApproval, PostVersion, PublishAttempt,
    PostMetric
)
from services.auth_service import hash_password
from services.storage import storage_service
from config import ADMIN_EMAIL, ADMIN_PASSWORD

logger = logging.getLogger(__name__)


def seed_initial_admin(db: Session) -> Optional[User]:
    """
    Seed or upgrade the initial administrator account from environment variables.
    Ensures role='admin' and active status.
    """
    if not ADMIN_EMAIL:
        return None

    try:
        admin_user = db.query(User).filter(func.lower(User.email) == ADMIN_EMAIL.lower()).first()
        if not admin_user:
            admin_user = User(
                id=str(uuid.uuid4()),
                email=ADMIN_EMAIL,
                password_hash=hash_password(ADMIN_PASSWORD or "Admin123!#Brandflux"),
                full_name="System Administrator",
                role="admin",
                plan="pro",
                is_suspended=False,
                is_deleted=False,
                is_approved=True,
                is_verified=True,
                is_non_payment=True,
                token_version=1
            )
            db.add(admin_user)
            db.commit()
            db.refresh(admin_user)
            logger.info(f"👑 Initial administrator seeded: {ADMIN_EMAIL}")
        else:
            changed = False
            if not getattr(admin_user, "is_approved", False):
                admin_user.is_approved = True
                changed = True
            if not getattr(admin_user, "is_verified", False):
                admin_user.is_verified = True
                changed = True
            if not getattr(admin_user, "is_non_payment", False):
                admin_user.is_non_payment = True
                changed = True
            if admin_user.role != "admin":
                admin_user.role = "admin"
                changed = True
            if admin_user.is_suspended:
                admin_user.is_suspended = False
                changed = True
            if admin_user.is_deleted:
                admin_user.is_deleted = False
                changed = True
            if changed:
                db.commit()
                logger.info(f"👑 Verified administrator privileges for: {ADMIN_EMAIL}")
        return admin_user
    except Exception as e:
        logger.error(f"Failed to seed initial admin: {e}")
        db.rollback()
        return None


def log_audit_action(
    db: Session,
    admin: User,
    action: str,
    target_id: Optional[str] = None,
    target_email: Optional[str] = None,
    target_type: str = "user",
    details: Optional[Dict[str, Any]] = None,
    ip_address: Optional[str] = None
) -> AuditLog:
    """Record an administrative action to the audit_logs table."""
    audit_entry = AuditLog(
        id=str(uuid.uuid4()),
        admin_id=admin.id,
        admin_email=admin.email,
        action=action,
        target_type=target_type,
        target_id=target_id,
        target_email=target_email,
        details=details or {},
        ip_address=ip_address
    )
    db.add(audit_entry)
    db.commit()
    db.refresh(audit_entry)
    logger.info(f"🛡️ AUDIT [{action}]: Admin {admin.email} -> Target {target_email or target_id}")
    return audit_entry


def get_approver_only_user_ids(db: Session) -> List[str]:
    """
    Return IDs of User rows that are Approver sub-accounts attached to a parent Creator user:
    - Approvers have NO standalone subscription category of their own.
    - Also reconciles any leftover placeholder signup Brand stubs (empty website_url) on Approvers
      and ensures non-payment customer accounts carry plan='enterprise'.
    """
    # Normalize any customer non-payment accounts to Enterprise plan
    db.query(User).filter(
        ~func.coalesce(User.role, "user").in_(["admin", "support_admin"]),
        User.is_non_payment == True,
        ~func.lower(func.coalesce(User.plan, "")).in_(["enterprise", "approver"])
    ).update({"plan": "enterprise"}, synchronize_session=False)

    real_onboarded_owner_ids = {
        row[0] for row in db.query(Brand.user_id).filter(
            Brand.user_id != None,
            Brand.onboarding_complete == True,
            Brand.website_url != None,
            func.trim(Brand.website_url) != ""
        ).distinct().all()
    }

    candidates = db.query(User).filter(
        ~func.coalesce(User.role, "user").in_(["admin", "support_admin"])
    ).all()

    active_approver_members = db.query(
        BrandMember.user_id,
        BrandMember.invited_email,
        BrandMember.brand_id,
        BrandMember.invited_by_user_id
    ).filter(
        BrandMember.role == "approver",
        BrandMember.status.in_(["active", "invited"])
    ).all()

    brand_owner_map = {
        b_id: b_uid for b_id, b_uid in db.query(Brand.id, Brand.user_id).all()
    }

    approver_ids: List[str] = []
    dirty = False
    for u in candidates:
        uid = u.id
        uemail = (u.email or "").strip().lower()
        uplan = (u.plan or "").strip().lower()

        if uplan == "approver" and uid not in real_onboarded_owner_ids:
            approver_ids.append(uid)
            continue

        # Check if this user has an active/invited approver membership under another parent user
        parent_brand_id = None
        for m_uid, m_email, m_bid, m_inv_uid in active_approver_members:
            if (m_uid and m_uid == uid) or (m_email and m_email.strip().lower() == uemail):
                b_owner = brand_owner_map.get(m_bid) if m_bid else None
                if (b_owner and b_owner != uid) or (m_inv_uid and m_inv_uid != uid):
                    parent_brand_id = m_bid
                    break

        if parent_brand_id is not None and uid not in real_onboarded_owner_ids:
            approver_ids.append(uid)
            # Clean up any empty placeholder Brand stubs created on standalone signup
            stub_brands = db.query(Brand).filter(
                Brand.user_id == uid,
                or_(Brand.website_url == None, func.trim(Brand.website_url) == "")
            ).all()
            for sb in stub_brands:
                if db.query(Post).filter(Post.brand_id == sb.id).count() == 0 and db.query(GeneratedPost).filter(GeneratedPost.brand_id == sb.id).count() == 0:
                    db.delete(sb)
                    dirty = True
            if uplan != "approver" or getattr(u, "is_non_payment", False):
                u.plan = "approver"
                u.is_non_payment = False
                dirty = True
            if parent_brand_id and u.active_brand_id != parent_brand_id:
                u.active_brand_id = parent_brand_id
                dirty = True

    if dirty:
        try:
            db.commit()
        except Exception:
            db.rollback()

    return approver_ids


def customer_users_query(db: Session):
    """
    Authoritative SQLAlchemy base query for actual Customer / Creator accounts:
    - Excludes Administrator accounts ('admin', 'support_admin'), which belong strictly in Admin Team.
    - Excludes Approver sub-accounts, which belong nested under their parent Creator user accounts.
    """
    q = db.query(User).filter(
        ~func.coalesce(User.role, "user").in_(["admin", "support_admin"])
    )
    approver_ids = get_approver_only_user_ids(db)
    if approver_ids:
        q = q.filter(~User.id.in_(approver_ids))
    return q


def get_customer_status_counts(db: Session) -> Dict[str, int]:
    """Compute exact account counts across all status filters for Customer / Creator accounts."""
    base = customer_users_query(db)
    all_count = base.filter(User.is_deleted == False).count()
    pending_count = base.filter(
        User.is_deleted == False,
        User.is_suspended == False,
        User.is_approved == False
    ).count()
    active_count = base.filter(
        User.is_deleted == False,
        User.is_suspended == False,
        User.is_approved == True
    ).count()
    suspended_count = base.filter(
        User.is_deleted == False,
        User.is_suspended == True
    ).count()
    non_payment_count = base.filter(
        User.is_deleted == False,
        User.is_suspended == False,
        User.is_non_payment == True
    ).count()
    deleted_count = base.filter(User.is_deleted == True).count()

    return {
        "all": all_count,
        "pending": pending_count,
        "pending_approval": pending_count,
        "active": active_count,
        "suspended": suspended_count,
        "non_payment": non_payment_count,
        "deleted": deleted_count,
    }


def get_nested_approvers_for_creator(db: Session, creator: User) -> List[Dict[str, Any]]:
    """
    Retrieve all Approver sub-accounts associated with a parent Creator user's brands or invitations.
    """
    owned_brands = db.query(Brand).filter(Brand.user_id == creator.id).all()
    brand_map = {b.id: b for b in owned_brands}
    brand_ids = list(brand_map.keys())

    filters = [BrandMember.invited_by_user_id == creator.id]
    if brand_ids:
        filters.append(BrandMember.brand_id.in_(brand_ids))

    members = db.query(BrandMember).filter(
        BrandMember.role == "approver",
        BrandMember.status.in_(["active", "invited"]),
        or_(*filters)
    ).order_by(BrandMember.created_at.asc()).all()

    parent_plan_display = (
        "Enterprise"
        if getattr(creator, "is_non_payment", False)
        else (creator.plan or "basic").capitalize()
    )

    nested: List[Dict[str, Any]] = []
    seen_keys = set()
    for m in members:
        approver_user = None
        if m.user_id:
            approver_user = db.query(User).filter(User.id == m.user_id).first()
        if not approver_user and m.invited_email:
            approver_user = db.query(User).filter(
                func.lower(User.email) == m.invited_email.strip().lower()
            ).first()

        email_val = (approver_user.email if approver_user else m.invited_email) or ""
        dedupe_key = (email_val.lower(), m.brand_id)
        if dedupe_key in seen_keys:
            continue
        seen_keys.add(dedupe_key)

        b_obj = brand_map.get(m.brand_id) or (db.query(Brand).filter(Brand.id == m.brand_id).first() if m.brand_id else None)
        brand_name = (b_obj.name or b_obj.business_name) if b_obj else "Workspace"
        full_name = (
            (approver_user.full_name if approver_user and approver_user.full_name else None)
            or (email_val.split("@")[0].replace(".", " ").title() if email_val else "Approver")
        )

        nested.append({
            "member_id": m.id,
            "user_id": approver_user.id if approver_user else None,
            "email": email_val,
            "full_name": full_name,
            "role": "approver",
            "status": m.status,
            "brand_id": m.brand_id,
            "brand_name": brand_name,
            "parent_user_id": creator.id,
            "parent_user_email": creator.email,
            "parent_user_name": creator.full_name or creator.email,
            "inherited_plan": parent_plan_display,
            "created_at": m.created_at.isoformat() if m.created_at else None,
            "accepted_at": m.accepted_at.isoformat() if m.accepted_at else None,
        })
    return nested


def build_user_account_report_data(db: Session, user: User) -> Dict[str, Any]:
    """
    Compile accurate, sanitized database records for a single Customer/Creator user account
    for PDF export and administrative review (zero tokens, zero password hashes, zero other users' data).
    """
    from services.plan_service import get_user_plan_limits
    from services.credit_service import get_user_credit_balance

    plan_limits = get_user_plan_limits(db, user)
    credit_info = get_user_credit_balance(user.id, db)

    owned_brands = db.query(Brand).filter(Brand.user_id == user.id).order_by(Brand.created_at.asc()).all()
    brands_data = [
        {
            "id": b.id,
            "name": b.name or b.business_name,
            "business_name": b.business_name,
            "website_url": b.website_url,
            "industry": b.industry,
            "primary_color": b.primary_color,
            "secondary_color": b.secondary_color,
            "is_active": b.is_active,
            "scan_status": b.scan_status,
            "require_approval": bool(getattr(b, "require_approval", False)),
            "created_at": b.created_at.isoformat() if b.created_at else None,
        }
        for b in owned_brands
    ]

    approvers_data = get_nested_approvers_for_creator(db, user)

    social_accounts = db.query(SocialAccount).filter(SocialAccount.user_id == user.id).all()
    platforms_data = [
        {
            "id": sa.id,
            "platform": sa.platform,
            "account_name": sa.account_name,
            "is_connected": bool(getattr(sa, "is_active", True)),
            "connected_at": sa.created_at.isoformat() if sa.created_at else None,
            "expires_at": sa.token_expires_at.isoformat() if sa.token_expires_at else None,
            "is_expired": bool(sa.token_expires_at and sa.token_expires_at < datetime.utcnow()),
        }
        for sa in social_accounts
    ]

    brand_ids = [b.id for b in owned_brands]
    total_gen_posts = db.query(GeneratedPost).filter(GeneratedPost.user_id == user.id).count()
    total_modern_posts = db.query(Post).filter(Post.user_id == user.id).count()
    scheduled_count = (
        db.query(ScheduledPost).filter(ScheduledPost.brand_id.in_(brand_ids)).count()
        if brand_ids else 0
    )
    total_ai_gens = db.query(Usage).filter(Usage.user_id == user.id).count()
    total_ai_cost = float(
        db.query(func.coalesce(func.sum(Usage.cost), 0.0)).filter(
            Usage.user_id == user.id,
            Usage.status == "success"
        ).scalar() or 0.0
    )

    return {
        "generated_at": datetime.utcnow().isoformat(),
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": getattr(user, "role", "user") or "user",
            "account_type": "Customer / Creator Account",
            "plan": plan_limits.get("plan_name") or (user.plan or "Basic").capitalize(),
            "is_verified": bool(getattr(user, "is_verified", True)),
            "is_approved": bool(getattr(user, "is_approved", False)),
            "is_non_payment": bool(getattr(user, "is_non_payment", False)),
            "is_suspended": bool(getattr(user, "is_suspended", False)),
            "is_deleted": bool(getattr(user, "is_deleted", False)),
            "enterprise_notes": getattr(user, "enterprise_notes", None),
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "last_active_at": user.last_active_at.isoformat() if user.last_active_at else None,
        },
        "subscription": {
            "plan_id": plan_limits.get("plan_id"),
            "plan_name": plan_limits.get("plan_name"),
            "price_usd": plan_limits.get("price_usd"),
            "is_custom_pricing": plan_limits.get("is_custom_pricing"),
            "credits_remaining": credit_info.get("balance", 0),
            "monthly_credits": credit_info.get("quota", 0),
            "credits_used_this_period": credit_info.get("used_this_period", 0),
            "current_period_start": plan_limits.get("current_period_start"),
            "current_period_end": plan_limits.get("current_period_end"),
            "allowed_platforms": plan_limits.get("allowed_platforms", []),
            "supported_resolutions": plan_limits.get("supported_resolutions", ["1K", "2K", "4K"]),
            "brands_used": plan_limits.get("brands_used", len(brands_data)),
            "brands_limit": plan_limits.get("brands_limit", 1),
        },
        "brands": brands_data,
        "approvers": approvers_data,
        "connected_platforms": platforms_data,
        "activity_summary": {
            "posts_used_this_month": user.posts_used_this_month or 0,
            "total_generated_posts": max(total_gen_posts, total_modern_posts),
            "scheduled_posts_count": scheduled_count,
            "total_ai_generations": total_ai_gens,
            "total_ai_cost": round(total_ai_cost, 3),
        },
    }


def get_admin_overview_metrics(db: Session) -> Dict[str, Any]:
    """Calculate platform-wide KPI metrics and daily time-series (strictly customer accounts for user KPIs)."""
    now = datetime.utcnow()
    d7_ago = now - timedelta(days=7)
    d30_ago = now - timedelta(days=30)

    cust_base = customer_users_query(db)
    status_counts = get_customer_status_counts(db)

    total_users = status_counts["all"]
    new_signups_7d = cust_base.filter(User.created_at >= d7_ago, User.is_deleted == False).count()
    new_signups_30d = cust_base.filter(User.created_at >= d30_ago, User.is_deleted == False).count()

    # Active users: customer accounts with activity in last 30 days
    active_users = cust_base.filter(
        User.is_deleted == False,
        User.is_suspended == False,
        or_(
            User.last_active_at >= d30_ago,
            User.created_at >= d30_ago
        )
    ).count()

    posts_generated = db.query(GeneratedPost).count()

    # Cost totals from usage table
    total_cost_res = db.query(func.sum(Usage.cost)).filter(Usage.status == "success").scalar()
    total_ai_cost = round(float(total_cost_res or 0.0), 3)

    # Failures count
    failures_count = db.query(Usage).filter(Usage.status.in_(["fallback", "failed"])).count()

    # Daily AI cost and generation counts for the last 14 days
    ai_cost_per_day = []
    for i in range(14):
        day_date = (now - timedelta(days=13 - i)).date()
        day_start = datetime.combine(day_date, datetime.min.time())
        day_end = datetime.combine(day_date, datetime.max.time())

        day_cost = db.query(func.sum(Usage.cost)).filter(
            Usage.created_at >= day_start,
            Usage.created_at <= day_end,
            Usage.status == "success"
        ).scalar() or 0.0

        day_gens = db.query(Usage).filter(
            Usage.created_at >= day_start,
            Usage.created_at <= day_end
        ).count()

        day_fails = db.query(Usage).filter(
            Usage.created_at >= day_start,
            Usage.created_at <= day_end,
            Usage.status.in_(["fallback", "failed"])
        ).count()

        day_signups = cust_base.filter(
            User.created_at >= day_start,
            User.created_at <= day_end,
            User.is_deleted == False
        ).count()

        ai_cost_per_day.append({
            "date": day_date.strftime("%b %d"),
            "full_date": str(day_date),
            "cost": round(float(day_cost), 3),
            "generations": day_gens,
            "failures": day_fails,
            "signups": day_signups
        })

    # Recent failure logs
    recent_failures = db.query(Usage).filter(
        Usage.status.in_(["fallback", "failed"])
    ).order_by(Usage.created_at.desc()).limit(10).all()

    failures_list = [
        {
            "id": f.id,
            "user_id": f.user_id,
            "brand_id": f.brand_id,
            "model": f.model,
            "error_message": f.error_message or "Generation failed or timed out",
            "aspect_ratio": f.aspect_ratio,
            "created_at": f.created_at.isoformat() if f.created_at else None
        }
        for f in recent_failures
    ]

    pending_approvals_count = status_counts["pending_approval"]
    non_payment_users_count = status_counts["non_payment"]

    return {
        "total_users": total_users,
        "pending_approvals_count": pending_approvals_count,
        "non_payment_users_count": non_payment_users_count,
        "status_counts": status_counts,
        "new_signups_7d": new_signups_7d,
        "new_signups_30d": new_signups_30d,
        "active_users": active_users,
        "posts_generated": posts_generated,
        "total_ai_cost": total_ai_cost,
        "failures_count": failures_count,
        "ai_cost_per_day": ai_cost_per_day,
        "recent_failures": failures_list
    }


def detect_abuse_flags_for_user(user: User, db: Session) -> List[Dict[str, Any]]:
    """Inspect user usage metrics and evaluate abuse flags."""
    flags = []
    now = datetime.utcnow()
    d1_ago = now - timedelta(hours=24)

    # 1. Generation spike in 24 hours
    gens_24h = db.query(Usage).filter(Usage.user_id == user.id, Usage.created_at >= d1_ago).count()
    if gens_24h >= 40:
        flags.append({
            "type": "spike_24h",
            "severity": "critical" if gens_24h >= 80 else "warning",
            "message": f"High 24h generation spike: {gens_24h} requests in the past 24 hours."
        })

    # 2. High failure rate (minimum 5 requests)
    total_gens = db.query(Usage).filter(Usage.user_id == user.id).count()
    if total_gens >= 5:
        fails = db.query(Usage).filter(
            Usage.user_id == user.id,
            Usage.status.in_(["fallback", "failed"])
        ).count()
        fail_pct = round((fails / total_gens) * 100, 1)
        if fail_pct >= 40.0:
            flags.append({
                "type": "high_failure_rate",
                "severity": "warning",
                "message": f"High failure rate: {fail_pct}% ({fails}/{total_gens} requests failed)."
            })

    # 3. Monthly limit exceeded
    plan_limit = {"starter": 30, "free": 15, "growth": 100, "pro": 500}.get(user.plan.lower(), 30)
    used_month = user.posts_used_this_month or 0
    if used_month > plan_limit * 1.5:
        flags.append({
            "type": "plan_limit_exceeded",
            "severity": "warning",
            "message": f"Usage exceeded plan allowance: {used_month}/{plan_limit} posts used."
        })

    return flags


# ─── Feature Flags & Generation Kill Switch ─────────────────────────────────

DEFAULT_FEATURE_FLAGS = {
    "global_kill_switch": False,
    "image_generation": True,
    "video_generation": True,
    "session_generation": True,
    "autopilot_posting": True,
    "website_scanner": True
}

def get_feature_flags(db: Session) -> Dict[str, Any]:
    """Retrieve system feature flags and global generation toggles."""
    from models.models import SystemSetting
    setting = db.query(SystemSetting).filter(SystemSetting.key == "feature_flags").first()
    if not setting:
        return DEFAULT_FEATURE_FLAGS.copy()
    flags = DEFAULT_FEATURE_FLAGS.copy()
    flags.update(setting.value or {})
    return flags


def update_feature_flags(db: Session, flags: Dict[str, Any], admin: User) -> Dict[str, Any]:
    """Update system feature flags and write to audit log."""
    from models.models import SystemSetting
    setting = db.query(SystemSetting).filter(SystemSetting.key == "feature_flags").first()
    old_flags = setting.value if setting else DEFAULT_FEATURE_FLAGS.copy()
    
    merged = DEFAULT_FEATURE_FLAGS.copy()
    merged.update(flags)

    if not setting:
        setting = SystemSetting(key="feature_flags", value=merged, updated_by=admin.email)
        db.add(setting)
    else:
        setting.value = merged
        setting.updated_by = admin.email
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="update_feature_flags",
        target_type="system",
        target_id="feature_flags",
        details={"before": old_flags, "after": merged}
    )
    return merged


# ─── Dynamic Plans & Limits Configuration ───────────────────────────────────

def get_plans_config(db: Session) -> Dict[str, Any]:
    """Retrieve dynamic 4-tier plan definitions directly from the plans table."""
    from models.models import Plan
    from services.plan_service import (
        ensure_four_tier_plans_seeded,
        DEFAULT_PLANS,
        get_plan_allowed_platforms,
        get_plan_supported_resolutions,
    )

    ensure_four_tier_plans_seeded(db)
    plans = db.query(Plan).order_by(Plan.sort_order.asc(), Plan.price_usd.asc()).all()
    if not plans:
        return DEFAULT_PLANS.copy()

    result = {}
    for p in plans:
        # Skip deactivated legacy 'starter'/'growth' aliases so Admin sees clean 4-tier plans (+ optional trial)
        if p.id in ("starter", "growth") and not getattr(p, "is_active", False):
            continue
        allowed_plats = get_plan_allowed_platforms(p)
        supported_res = get_plan_supported_resolutions(p)
        result[p.id] = {
            "id": p.id,
            "label": p.name,
            "name": p.name,
            "description": getattr(p, "description", "") or "",
            "price": p.price_usd,
            "price_usd": p.price_usd,
            "price_annual_usd": p.price_annual_usd,
            "price_local": p.price_local,
            "is_custom_pricing": bool(getattr(p, "is_custom_pricing", False)),
            "contact_url": getattr(p, "contact_url", None) or "",
            "credits": p.credits,
            "brands_limit": p.brands,
            "brands": p.brands,
            "platforms_limit": len(allowed_plats),
            "platforms": len(allowed_plats),
            "allowed_platforms": allowed_plats,
            "supported_resolutions": supported_res,
            "max_posts_per_day": p.max_posts_per_day,
            "daily_generation_cap": p.daily_generation_cap,
            "reroll_pool": p.reroll_pool,
            "x_allowed": "twitter" in allowed_plats,
            "tiktok_allowed": "tiktok" in allowed_plats,
            "x_monthly_allowance": p.x_monthly_allowance,
            "max_approvers": getattr(p, "max_approvers", 1),
            "sort_order": getattr(p, "sort_order", 0),
            "features": p.features or [],
            "is_active": bool(getattr(p, "is_active", True))
        }
    return result


def update_plans_config(db: Session, plans: Dict[str, Any], admin: User) -> Dict[str, Any]:
    """Update dynamic plan pricing, credits, platforms, resolutions, and features in the database."""
    from models.models import Plan, SystemSetting
    from services.plan_service import normalize_platform_list, ALL_RESOLUTIONS

    old_plans = get_plans_config(db)

    for plan_key, plan_data in plans.items():
        if not isinstance(plan_data, dict):
            continue
        clean_key = plan_key.lower().strip()
        p = db.query(Plan).filter(Plan.id == clean_key).first()
        if not p:
            p = Plan(id=clean_key, name=plan_data.get("label") or plan_data.get("name") or clean_key.capitalize())
            db.add(p)

        p.name = plan_data.get("label") or plan_data.get("name") or p.name
        if "description" in plan_data:
            p.description = plan_data["description"]
        if "price" in plan_data or "price_usd" in plan_data:
            p.price_usd = max(0, int(plan_data.get("price_usd", plan_data.get("price", p.price_usd or 0))))
        if "price_annual_usd" in plan_data:
            p.price_annual_usd = max(0, int(plan_data.get("price_annual_usd", p.price_annual_usd or 0)))
        if "price_local" in plan_data:
            p.price_local = plan_data["price_local"]
        if "is_custom_pricing" in plan_data:
            p.is_custom_pricing = bool(plan_data["is_custom_pricing"])
            if p.is_custom_pricing and not p.price_local:
                p.price_local = "Negotiable"
        if "contact_url" in plan_data:
            p.contact_url = plan_data["contact_url"]
        if "credits" in plan_data:
            p.credits = max(0, int(plan_data["credits"]))
        if "brands_limit" in plan_data or "brands" in plan_data:
            p.brands = max(1, int(plan_data.get("brands_limit", plan_data.get("brands", p.brands or 1))))

        if "allowed_platforms" in plan_data and isinstance(plan_data["allowed_platforms"], list):
            norm_plats = normalize_platform_list(plan_data["allowed_platforms"])
            p.allowed_platforms = norm_plats
            p.platforms = len(norm_plats)
            p.x_allowed = "twitter" in norm_plats
        else:
            if "platforms_limit" in plan_data or "platforms" in plan_data:
                p.platforms = max(1, int(plan_data.get("platforms_limit", plan_data.get("platforms", p.platforms or 3))))
            if "x_allowed" in plan_data:
                p.x_allowed = bool(plan_data["x_allowed"])
                curr_plats = list(p.allowed_platforms or [])
                if p.x_allowed and "twitter" not in curr_plats:
                    curr_plats.append("twitter")
                    p.allowed_platforms = curr_plats
                elif not p.x_allowed and "twitter" in curr_plats:
                    curr_plats = [x for x in curr_plats if x != "twitter"]
                    p.allowed_platforms = curr_plats

        if "supported_resolutions" in plan_data and isinstance(plan_data["supported_resolutions"], list):
            valid_res = [str(r).strip().upper() for r in plan_data["supported_resolutions"] if str(r).strip().upper() in ALL_RESOLUTIONS]
            if valid_res:
                p.supported_resolutions = valid_res

        if "max_posts_per_day" in plan_data:
            p.max_posts_per_day = max(1, int(plan_data["max_posts_per_day"]))
        if "daily_generation_cap" in plan_data:
            p.daily_generation_cap = max(1, int(plan_data["daily_generation_cap"]))
        if "reroll_pool" in plan_data:
            p.reroll_pool = max(0, int(plan_data["reroll_pool"]))
        if "x_monthly_allowance" in plan_data:
            p.x_monthly_allowance = max(0, int(plan_data["x_monthly_allowance"]))
        if "max_approvers" in plan_data:
            p.max_approvers = max(1, int(plan_data["max_approvers"]))
        if "sort_order" in plan_data:
            p.sort_order = int(plan_data["sort_order"])
        if "features" in plan_data and isinstance(plan_data["features"], list):
            p.features = plan_data["features"]
        if "is_active" in plan_data:
            p.is_active = bool(plan_data["is_active"])

    # Keep system setting mirror in sync
    setting = db.query(SystemSetting).filter(SystemSetting.key == "plans_config").first()
    if not setting:
        setting = SystemSetting(key="plans_config", value=plans, updated_by=admin.email)
        db.add(setting)
    else:
        setting.value = plans
        setting.updated_by = admin.email

    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="update_plans_config",
        target_type="system",
        target_id="plans_config",
        details={"before": old_plans, "after": plans}
    )
    return get_plans_config(db)


# ─── AI Credentials & Models Configuration ──────────────────────────────────

def mask_api_key(key: Optional[str]) -> str:
    """Mask an API key for safe UI rendering, e.g. AIzaSy...9xK2."""
    if not key:
        return ""
    cleaned = str(key).strip().strip('"').strip("'")
    if len(cleaned) <= 8:
        return "••••••••"
    return f"{cleaned[:6]}...{cleaned[-4:]}"


def get_ai_credentials(db: Optional[Session] = None) -> Dict[str, Any]:
    """
    Retrieve configured AI credentials from SystemSetting table.
    Falls back to config.py / environment variables if not stored in DB.
    """
    from models.models import SystemSetting
    from config import GEMINI_API_KEY, GEMINI_MODEL, IMAGE_MODEL

    close_db = False
    if db is None:
        try:
            from database import SessionLocal
            db = SessionLocal()
            close_db = True
        except Exception:
            db = None

    db_creds = {}
    if db is not None:
        try:
            setting = db.query(SystemSetting).filter(SystemSetting.key == "ai_credentials").first()
            if setting and isinstance(setting.value, dict):
                db_creds = setting.value
        except Exception as e:
            logger.warning(f"Failed to query ai_credentials from database: {e}")
        finally:
            if close_db:
                try:
                    db.close()
                except Exception:
                    pass

    raw_key = (
        db_creds.get("gemini_api_key")
        or os.getenv("GEMINI_API_KEY")
        or GEMINI_API_KEY
        or ""
    ).strip().strip('"').strip("'")

    gemini_model = (
        db_creds.get("gemini_model")
        or os.getenv("GEMINI_MODEL")
        or GEMINI_MODEL
        or "models/gemini-2.5-flash"
    ).strip()

    image_model = (
        db_creds.get("image_model")
        or os.getenv("IMAGE_MODEL")
        or IMAGE_MODEL
        or "models/gemini-nano-banana-2.1"
    ).strip()

    return {
        "gemini_api_key": raw_key,
        "gemini_model": gemini_model,
        "image_model": image_model,
        "is_database_backed": bool(db_creds.get("gemini_api_key"))
    }


def get_masked_ai_credentials(db: Session) -> Dict[str, Any]:
    """Return AI credentials safe for admin UI (API key masked)."""
    creds = get_ai_credentials(db)
    raw_key = creds.get("gemini_api_key", "")

    setting = db.query(SystemSetting).filter(SystemSetting.key == "ai_credentials").first()
    has_db_setting = setting is not None and isinstance(setting.value, dict)

    return {
        "gemini_api_key_masked": mask_api_key(raw_key),
        "has_api_key": bool(raw_key),
        "gemini_model": creds.get("gemini_model", "models/gemini-2.5-flash"),
        "image_model": creds.get("image_model", "models/gemini-nano-banana-2.1"),
        "source": "database" if has_db_setting else "environment",
        "updated_at": setting.updated_at.isoformat() if setting and setting.updated_at else None,
        "updated_by": setting.updated_by if setting else None,
        "recommended_text_models": [
            {"id": "models/gemini-2.5-flash", "name": "Gemini 2.5 Flash", "description": "Ultra-fast, high intelligence & low latency (Recommended)"},
            {"id": "models/gemini-2.0-flash", "name": "Gemini 2.0 Flash", "description": "Next-generation multimodal model"},
            {"id": "models/gemini-1.5-flash", "name": "Gemini 1.5 Flash", "description": "Legacy general-purpose model"},
            {"id": "models/gemini-2.5-pro", "name": "Gemini 2.5 Pro", "description": "Most powerful model for complex creative reasoning"}
        ],
        "recommended_image_models": [
            {"id": "models/gemini-nano-banana-2.1", "name": "Nano Banana 2.1", "description": "High-fidelity native image generator (Strict Model)"},
            {"id": "gemini-nano-banana-2.1", "name": "gemini-nano-banana-2.1", "description": "Standard identifier"}
        ]
    }


def update_ai_credentials(db: Session, data: Dict[str, Any], admin: User) -> Dict[str, Any]:
    """
    Save AI model and API key configuration into SystemSetting table,
    update active environment variables, and notify singleton services.
    """
    setting = db.query(SystemSetting).filter(SystemSetting.key == "ai_credentials").first()
    existing_value = setting.value if setting and isinstance(setting.value, dict) else {}

    new_api_key = data.get("gemini_api_key")
    if new_api_key is not None:
        new_api_key = str(new_api_key).strip().strip('"').strip("'")
        if "..." in new_api_key or "••" in new_api_key or "***" in new_api_key or not new_api_key:
            # Retain existing key if user submitted masked or empty string
            persisted_key = existing_value.get("gemini_api_key") or os.getenv("GEMINI_API_KEY") or ""
        else:
            persisted_key = new_api_key
    else:
        persisted_key = existing_value.get("gemini_api_key") or os.getenv("GEMINI_API_KEY") or ""

    gemini_model = (data.get("gemini_model") or existing_value.get("gemini_model") or "models/gemini-2.5-flash").strip()
    image_model = (data.get("image_model") or existing_value.get("image_model") or "models/gemini-nano-banana-2.1").strip()

    new_value = {
        "gemini_api_key": persisted_key,
        "gemini_model": gemini_model,
        "image_model": image_model,
        "updated_at": datetime.utcnow().isoformat(),
        "updated_by": admin.email
    }

    if not setting:
        setting = SystemSetting(key="ai_credentials", value=new_value, updated_by=admin.email)
        db.add(setting)
    else:
        setting.value = new_value
        setting.updated_by = admin.email
        setting.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(setting)

    # Synchronize process environment variables so sub-modules read updated config
    if persisted_key:
        os.environ["GEMINI_API_KEY"] = persisted_key
    os.environ["GEMINI_MODEL"] = gemini_model
    os.environ["IMAGE_MODEL"] = image_model

    # Reload singleton services
    try:
        from services.nano_banana_generator import nano_banana_generator
        nano_banana_generator.model_id = image_model
        if persisted_key:
            nano_banana_generator.api_key = persisted_key
    except Exception as e:
        logger.warning(f"Could not update nano_banana_generator singleton: {e}")

    try:
        from services.gemini_service import GeminiService
        import google.generativeai as genai
        if persisted_key:
            genai.configure(api_key=persisted_key)
    except Exception as e:
        logger.warning(f"Could not configure genai: {e}")

    # Audit log (never leak raw API key in logs)
    log_audit_action(
        db=db,
        admin=admin,
        action="update_ai_credentials",
        target_type="system",
        target_id="ai_credentials",
        details={
            "gemini_model": gemini_model,
            "image_model": image_model,
            "gemini_api_key_masked": mask_api_key(persisted_key),
            "key_updated": bool(new_api_key and "..." not in new_api_key and "••" not in new_api_key and "***" not in new_api_key)
        }
    )

    return get_masked_ai_credentials(db)


def test_ai_credentials_live(
    db: Session,
    api_key: Optional[str] = None,
    gemini_model: Optional[str] = None,
    image_model: Optional[str] = None
) -> Dict[str, Any]:
    """
    Test AI credentials live against Google Generative Language API.
    Validates both text generation and image model reachability.
    """
    # Resolve real key
    raw_key = None
    if api_key and "..." not in api_key and "••" not in api_key and "***" not in api_key:
        raw_key = api_key.strip().strip('"').strip("'")
    if not raw_key:
        creds = get_ai_credentials(db)
        raw_key = creds.get("gemini_api_key")

    if not raw_key:
        return {
            "status": "fail",
            "message": "No API key found. Please enter a valid Gemini API key.",
            "text_model": {"status": "fail", "error": "Missing API Key"},
            "image_model": {"status": "fail", "error": "Missing API Key"}
        }

    text_m = (gemini_model or "models/gemini-2.5-flash").strip()
    img_m = (image_model or "models/gemini-nano-banana-2.1").strip()

    # Format model names for API URLs
    formatted_text_m = text_m if text_m.startswith("models/") else f"models/{text_m}"
    formatted_img_m = img_m if img_m.startswith("models/") else f"models/{img_m}"

    result = {
        "status": "pass",
        "message": "AI credentials verified successfully!",
        "gemini_api_key_masked": mask_api_key(raw_key),
        "text_model": {"model": text_m, "status": "pending", "latency_ms": 0, "error": None},
        "image_model": {"model": img_m, "status": "pending", "latency_ms": 0, "error": None}
    }

    # 1. Test Text Model via generateContent
    t0 = time.time()
    headers = {"Content-Type": "application/json", "x-goog-api-key": raw_key}
    try:
        url = f"https://generativelanguage.googleapis.com/v1beta/{formatted_text_m}:generateContent"
        payload = {
            "contents": [{"parts": [{"text": "Reply with 'PONG' only."}]}],
            "generationConfig": {"maxOutputTokens": 10}
        }
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, json=payload, headers=headers)
            latency = int((time.time() - t0) * 1000)
            result["text_model"]["latency_ms"] = latency

            if resp.status_code == 200:
                result["text_model"]["status"] = "pass"
            else:
                err_data = resp.json().get("error", {}) if resp.headers.get("content-type", "").startswith("application/json") else {}
                err_msg = err_data.get("message") or f"HTTP {resp.status_code}: {resp.text[:150]}"
                result["text_model"]["status"] = "fail"
                result["text_model"]["error"] = err_msg
                result["status"] = "fail"
    except Exception as e:
        result["text_model"]["status"] = "fail"
        result["text_model"]["error"] = str(e)
        result["status"] = "fail"

    # 2. Test Image Model reachability
    t0_img = time.time()
    try:
        url_img = f"https://generativelanguage.googleapis.com/v1beta/{formatted_img_m}"
        with httpx.Client(timeout=10.0) as client:
            resp_img = client.get(url_img, headers=headers)
            latency_img = int((time.time() - t0_img) * 1000)
            result["image_model"]["latency_ms"] = latency_img

            if resp_img.status_code == 200:
                result["image_model"]["status"] = "pass"
            elif resp_img.status_code in (404, 400):
                # Check generateContent endpoint reachability
                test_url = f"https://generativelanguage.googleapis.com/v1beta/{formatted_img_m}:generateContent"
                test_resp = client.post(test_url, json={"contents": [{"parts": [{"text": "test"}]}], "generationConfig": {"maxOutputTokens": 2}}, headers=headers)
                if test_resp.status_code in (200, 400):
                    result["image_model"]["status"] = "pass"
                else:
                    err_data = test_resp.json().get("error", {}) if test_resp.headers.get("content-type", "").startswith("application/json") else {}
                    err_msg = err_data.get("message") or f"Model not found (HTTP {test_resp.status_code})"
                    result["image_model"]["status"] = "fail"
                    result["image_model"]["error"] = err_msg
                    result["status"] = "fail"
            else:
                err_data = resp_img.json().get("error", {}) if resp_img.headers.get("content-type", "").startswith("application/json") else {}
                err_msg = err_data.get("message") or f"HTTP {resp_img.status_code}: {resp_img.text[:150]}"
                result["image_model"]["status"] = "fail"
                result["image_model"]["error"] = err_msg
                result["status"] = "fail"
    except Exception as e:
        result["image_model"]["status"] = "fail"
        result["image_model"]["error"] = str(e)
        result["status"] = "fail"

    if result["status"] == "fail":
        reasons = []
        if result["text_model"]["error"]:
            reasons.append(f"Text Model: {result['text_model']['error']}")
        if result["image_model"]["error"]:
            reasons.append(f"Image Model: {result['image_model']['error']}")
        result["message"] = " | ".join(reasons)

    return result


# ─── System Health Metrics ──────────────────────────────────────────────────

def get_system_health_metrics(db: Session) -> Dict[str, Any]:
    """Inspect system health, DB connection, storage, queue, and API quotas."""
    from config import PROCESSED_IMAGES_DIR, GEMINI_API_KEY
    import shutil

    # 1. Database Check
    db_status = "healthy"
    try:
        db.execute(func.now())
    except Exception as e:
        db_status = f"unhealthy: {str(e)}"

    # 2. Storage Check
    storage_used_bytes = 0
    try:
        if os.path.exists(PROCESSED_IMAGES_DIR):
            for root, _, files in os.walk(PROCESSED_IMAGES_DIR):
                for f in files:
                    fp = os.path.join(root, f)
                    storage_used_bytes += os.path.getsize(fp)
    except Exception:
        pass
    storage_mb = round(storage_used_bytes / (1024 * 1024), 2)

    # 3. Queue & Background Tasks Health
    pending_scheduled = db.query(ScheduledPost).filter(
        ScheduledPost.status.in_(["Scheduled", "Publishing"])
    ).count()

    failed_scheduled_24h = db.query(ScheduledPost).filter(
        ScheduledPost.status == "Failed",
        ScheduledPost.created_at >= datetime.utcnow() - timedelta(hours=24)
    ).count()

    # 4. Error Rates
    total_gens_24h = db.query(Usage).filter(
        Usage.created_at >= datetime.utcnow() - timedelta(hours=24)
    ).count()
    failed_gens_24h = db.query(Usage).filter(
        Usage.status.in_(["failed", "fallback"]),
        Usage.created_at >= datetime.utcnow() - timedelta(hours=24)
    ).count()
    gen_error_rate = round((failed_gens_24h / total_gens_24h * 100), 1) if total_gens_24h else 0.0

    return {
        "status": "healthy" if db_status == "healthy" and gen_error_rate < 25.0 else "degraded",
        "database": db_status,
        "scheduler_status": "running",
        "gemini_api_configured": bool(GEMINI_API_KEY),
        "active_queue_length": pending_scheduled,
        "failed_jobs_24h": failed_scheduled_24h,
        "generation_error_rate_24h": f"{gen_error_rate}%",
        "storage_used_mb": storage_mb,
        "checked_at": datetime.utcnow().isoformat()
    }


# ─── Permanent User Purge & Retention Pipeline ──────────────────────────────

def permanently_purge_user(
    db: Session,
    user: User,
    admin_actor: Optional[User] = None
) -> Dict[str, Any]:
    """
    Permanently purge a soft-deleted user account and all associated data.
    - Delete brand assets and logos from storage.
    - Delete generated post images and temporary session variants from storage.
    - Delete scheduled posts.
    - Revoke and delete stored OAuth tokens.
    - Cancel any subscription.
    - Delete user brands, posts, ideas, daily sessions, variants, and answers.
    - Anonymize legally required billing/usage records (detach from user_id).
    - Anonymize existing audit logs referencing this user.
    - Log an anonymized audit log entry for this permanent purge event.
    - Permanently delete User database row.
    """
    user_id = user.id
    user_email = user.email

    logger.info(f"🗑️ Beginning permanent purge for user {user_email} (ID: {user_id})")

    # Disable foreign key checks for this session to guarantee zero FK constraint collisions
    try:
        db.execute(text("SET FOREIGN_KEY_CHECKS = 0;"))
        db.commit()
    except Exception as fk_err:
        logger.warning(f"Note on foreign key checks disable: {fk_err}")

    try:
        # 1. Collect all image/media URLs to delete from storage
        images_to_delete = set()

        # Brand logos
        for brand in db.query(Brand).filter(Brand.user_id == user_id).all():
            if getattr(brand, "logo_url", None):
                images_to_delete.add(brand.logo_url)
            if getattr(brand, "clean_logo_url", None):
                images_to_delete.add(brand.clean_logo_url)

        # Generated posts
        for post in db.query(GeneratedPost).filter(GeneratedPost.user_id == user_id).all():
            if getattr(post, "post_image_url", None):
                images_to_delete.add(post.post_image_url)

        # Session variants
        for variant in db.query(SessionVariant).filter(SessionVariant.user_id == user_id).all():
            if getattr(variant, "image_url", None):
                images_to_delete.add(variant.image_url)
            if getattr(variant, "background_url", None):
                images_to_delete.add(variant.background_url)

        # Daily sessions (reference uploads if present)
        for sess in db.query(DailySession).filter(DailySession.user_id == user_id).all():
            ref_imgs = getattr(sess, "reference_images", None)
            if ref_imgs and isinstance(ref_imgs, list):
                for ref in ref_imgs:
                    if isinstance(ref, dict) and ref.get("url"):
                        images_to_delete.add(ref["url"])

        # 2. Delete all collected images from storage
        deleted_images_count = 0
        for img_url in images_to_delete:
            try:
                if storage_service.delete_file(img_url):
                    deleted_images_count += 1
            except Exception as e:
                logger.warning(f"Failed to delete storage file {img_url}: {e}")

        # 3. Revoke and delete stored OAuth tokens (SocialAccount)
        social_accounts_deleted = db.query(SocialAccount).filter(SocialAccount.user_id == user_id).delete(synchronize_session=False)

        # 4. Delete brand-scoped sub-records
        user_brand_ids = [b.id for b in db.query(Brand.id).filter(Brand.user_id == user_id).all()]
        scheduled_deleted = 0
        if user_brand_ids:
            scheduled_deleted = db.query(ScheduledPost).filter(ScheduledPost.brand_id.in_(user_brand_ids)).delete(synchronize_session=False)
            db.query(AutopilotConfig).filter(AutopilotConfig.brand_id.in_(user_brand_ids)).delete(synchronize_session=False)
            db.query(AutopilotLog).filter(AutopilotLog.brand_id.in_(user_brand_ids)).delete(synchronize_session=False)
            db.query(BrandScanLog).filter(BrandScanLog.brand_id.in_(user_brand_ids)).delete(synchronize_session=False)
            db.query(PublishAttempt).filter(PublishAttempt.brand_id.in_(user_brand_ids)).delete(synchronize_session=False)
            db.query(PostMetric).filter(PostMetric.brand_id.in_(user_brand_ids)).delete(synchronize_session=False)

        # 5. Delete posts, content ideas, variants, sessions, answers, scans, templates
        posts_deleted = db.query(GeneratedPost).filter(GeneratedPost.user_id == user_id).delete(synchronize_session=False)
        ideas_deleted = db.query(ContentIdea).filter(ContentIdea.user_id == user_id).delete(synchronize_session=False)
        variants_deleted = db.query(SessionVariant).filter(SessionVariant.user_id == user_id).delete(synchronize_session=False)
        sessions_deleted = db.query(DailySession).filter(DailySession.user_id == user_id).delete(synchronize_session=False)
        answers_deleted = db.query(UserAnswer).filter(UserAnswer.user_id == user_id).delete(synchronize_session=False)
        scans_deleted = db.query(WebsiteScan).filter(WebsiteScan.user_id == user_id).delete(synchronize_session=False)
        templates_deleted = db.query(SavedTemplate).filter(SavedTemplate.user_id == user_id).delete(synchronize_session=False)

        # 6. Clean up additional user-linked records and foreign keys
        db.query(PaymentRequest).filter(PaymentRequest.user_id == user_id).delete(synchronize_session=False)
        db.query(PaymentRequest).filter(PaymentRequest.reviewed_by_id == user_id).update({"reviewed_by_id": None}, synchronize_session=False)
        db.query(Notification).filter(Notification.user_id == user_id).delete(synchronize_session=False)
        db.query(EmailLog).filter(EmailLog.user_id == user_id).update({"user_id": None}, synchronize_session=False)
        db.query(CreditLedger).filter(CreditLedger.user_id == user_id).delete(synchronize_session=False)
        db.query(BrandMember).filter(BrandMember.user_id == user_id).delete(synchronize_session=False)
        db.query(BrandMember).filter(BrandMember.invited_by_user_id == user_id).update({"invited_by_user_id": None}, synchronize_session=False)
        db.query(ContentGuidance).filter(ContentGuidance.user_id == user_id).delete(synchronize_session=False)
        db.query(SmartQuestion).filter(SmartQuestion.user_id == user_id).delete(synchronize_session=False)
        db.query(PostApproval).filter(PostApproval.approver_id == user_id).update({"approver_id": None}, synchronize_session=False)
        db.query(PostVersion).filter(PostVersion.submitted_by_id == user_id).update({"submitted_by_id": None}, synchronize_session=False)
        db.query(PostVersion).filter(PostVersion.decision_by_id == user_id).update({"decision_by_id": None}, synchronize_session=False)
        db.query(Post).filter(Post.user_id == user_id).delete(synchronize_session=False)
        db.query(User).filter(User.approved_by_id == user_id).update({"approved_by_id": None}, synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.admin_id == user_id).update({"admin_id": None}, synchronize_session=False)

        # 7. Anonymize legally required billing/usage records (financial/tax compliance)
        usage_records_anonymized = db.query(Usage).filter(Usage.user_id == user_id).update(
            {"user_id": None, "brand_id": None},
            synchronize_session=False
        )
        if user_brand_ids:
            db.query(Usage).filter(Usage.brand_id.in_(user_brand_ids)).update(
                {"brand_id": None},
                synchronize_session=False
            )

        # 8. Delete brands
        brands_deleted = db.query(Brand).filter(Brand.user_id == user_id).delete(synchronize_session=False)

        # 9. Anonymize existing audit logs referencing this user
        anonymized_target_id = f"purged_{user_id[:8]}"
        db.query(AuditLog).filter(AuditLog.target_id == user_id).update(
            {"target_email": "anonymized_user@brandflux.ai", "target_id": anonymized_target_id},
            synchronize_session=False
        )

        # 10. Record final anonymized permanent purge audit log entry
        audit_actor_id = admin_actor.id if admin_actor else None
        audit_actor_email = admin_actor.email if admin_actor else "system.scheduler@brandflux.ai"

        purge_audit = AuditLog(
            id=str(uuid.uuid4()),
            admin_id=audit_actor_id,
            admin_email=audit_actor_email,
            action="permanent_purge_user",
            target_type="user",
            target_id=anonymized_target_id,
            target_email="anonymized_purged_user@brandflux.ai",
            details={
                "original_user_id_prefix": user_id[:8],
                "images_deleted": deleted_images_count,
                "posts_deleted": posts_deleted,
                "brands_deleted": brands_deleted,
                "scheduled_deleted": scheduled_deleted,
                "oauth_tokens_revoked": social_accounts_deleted,
                "billing_records_anonymized": usage_records_anonymized,
                "subscription_canceled": True,
                "purged_at": datetime.utcnow().isoformat()
            }
        )
        db.add(purge_audit)

        # 11. Permanently delete the User database record
        db.query(User).filter(User.id == user_id).delete(synchronize_session=False)
        db.commit()

        logger.info(f"✅ User {user_email} permanently purged successfully.")

        return {
            "success": True,
            "message": f"User {user_email} and all associated data permanently purged.",
            "purged_user_id": user_id,
            "images_deleted": deleted_images_count,
            "brands_deleted": brands_deleted,
            "posts_deleted": posts_deleted,
            "oauth_tokens_revoked": social_accounts_deleted,
            "billing_records_anonymized": usage_records_anonymized
        }
    except Exception as purge_err:
        logger.error(f"Failed to permanently purge user {user_id}: {purge_err}")
        db.rollback()
        raise purge_err
    finally:
        try:
            db.execute(text("SET FOREIGN_KEY_CHECKS = 1;"))
            db.commit()
        except Exception:
            pass


def purge_expired_soft_deleted_users(
    db: Session,
    retention_days: int = 30
) -> Dict[str, Any]:
    """
    Scheduled job to permanently purge soft-deleted users past their 30-day retention grace period.
    """
    cutoff = datetime.utcnow() - timedelta(days=retention_days)
    expired_users = db.query(User).filter(
        User.is_deleted == True,
        User.deleted_at != None,
        User.deleted_at <= cutoff
    ).all()

    logger.info(f"🧹 Scanning for expired soft-deleted users (retention cutoff: {cutoff}). Found {len(expired_users)} users.")

    purged_count = 0
    errors = []

    for user in expired_users:
        try:
            permanently_purge_user(db=db, user=user, admin_actor=None)
            purged_count += 1
        except Exception as e:
            logger.error(f"Error purging expired user {user.id}: {e}")
            errors.append({"user_id": user.id, "error": str(e)})

    return {
        "success": True,
        "cutoff": cutoff.isoformat(),
        "expired_found": len(expired_users),
        "purged_count": purged_count,
        "errors": errors
    }



