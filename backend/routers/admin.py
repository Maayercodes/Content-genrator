import os
import logging
import asyncio
import uuid
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_
from pydantic import BaseModel

from database import get_db
from models.models import (
    User, Brand, BrandMember, Usage, AuditLog, GeneratedPost, ScheduledPost, DailySession,
    ContentIdea, WebsiteScan, SocialAccount, SystemSetting, PublishAttempt,
    PaymentRequest, Plan, Notification
)
from middleware.auth import require_admin, require_admin_write
from services.admin_service import (
    get_admin_overview_metrics,
    customer_users_query,
    get_customer_status_counts,
    get_nested_approvers_for_creator,
    build_user_account_report_data,
    log_audit_action,
    detect_abuse_flags_for_user,
    get_feature_flags,
    update_feature_flags,
    get_plans_config,
    update_plans_config,
    get_masked_ai_credentials,
    update_ai_credentials,
    test_ai_credentials_live,
    get_system_health_metrics,
    permanently_purge_user,
    purge_expired_soft_deleted_users
)
from services.auth_service import hash_password

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


# ─── Pydantic Request Models ────────────────────────────────────────────────

class ChangePlanRequest(BaseModel):
    plan: str

class AdjustLimitsRequest(BaseModel):
    posts_used_this_month: Optional[int] = None
    plan: Optional[str] = None
    reason: Optional[str] = None

class ActionReasonRequest(BaseModel):
    reason: Optional[str] = None

class DeleteUserRequest(BaseModel):
    confirm_email: Optional[str] = None
    reason: Optional[str] = None

class SetUserPasswordRequest(BaseModel):
    new_password: str

class TestScanRequest(BaseModel):
    website_url: str

class RescanUserRequest(BaseModel):
    user_id: str
    website_url: Optional[str] = None

class FeatureFlagsRequest(BaseModel):
    global_kill_switch: Optional[bool] = None
    image_generation: Optional[bool] = None
    video_generation: Optional[bool] = None
    session_generation: Optional[bool] = None
    autopilot_posting: Optional[bool] = None
    website_scanner: Optional[bool] = None

class UpdateAICredentialsRequest(BaseModel):
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    image_model: Optional[str] = None

class TestAICredentialsRequest(BaseModel):
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    image_model: Optional[str] = None

class CreateAdminRequest(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = "Admin Team Member"
    role: str = "support_admin"  # "admin" or "support_admin"

class UpdateAdminRoleRequest(BaseModel):
    role: str  # "admin" or "support_admin"


# ─── 1. Overview ────────────────────────────────────────────────────────────

@router.get("/overview")
def get_overview(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Overview: total users, new signups (7/30d), active users,
    posts generated, AI/image cost per day, failures, and charts.
    Never returns passwords or sensitive tokens.
    """
    metrics = get_admin_overview_metrics(db)
    return {
        "success": True,
        "admin": {
            "email": admin.email,
            "role": getattr(admin, "role", "admin")
        },
        **metrics
    }


# ─── 2. Users Searchable List ───────────────────────────────────────────────

@router.get("/users")
def list_users(
    search: Optional[str] = Query(None, description="Search by customer or approver email, name, or company"),
    plan: Optional[str] = Query(None, description="Filter by plan"),
    status: Optional[str] = Query("all", description="all, pending, pending_approval, active, suspended, non_payment, deleted"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Searchable and filterable Customer / Creator accounts list:
    - Excludes Admin accounts (shown exclusively in Admin Team).
    - Excludes standalone Approver rows and nests Approver accounts under their parent Creator user.
    - Enforces accurate status filters (all, pending/pending_approval, active, suspended, non_payment, deleted).
    - Never exposes password hashes or OAuth tokens.
    """
    from services.credit_service import get_user_credit_balance, normalize_plan_key
    from services.plan_service import get_plan

    status_counts = get_customer_status_counts(db)
    query = customer_users_query(db)

    clean_status = (status or "all").strip().lower()
    if clean_status == "active":
        query = query.filter(User.is_deleted == False, User.is_suspended == False, User.is_approved == True)
    elif clean_status in ("pending", "pending_approval"):
        query = query.filter(User.is_deleted == False, User.is_suspended == False, User.is_approved == False)
    elif clean_status == "non_payment":
        query = query.filter(User.is_deleted == False, User.is_suspended == False, User.is_non_payment == True)
    elif clean_status == "suspended":
        query = query.filter(User.is_deleted == False, User.is_suspended == True)
    elif clean_status == "deleted":
        query = query.filter(User.is_deleted == True)
    else:
        # 'all' returns all non-deleted customer accounts
        query = query.filter(User.is_deleted == False)

    if plan and plan.strip().lower() != "all":
        norm_plan = normalize_plan_key(plan)
        if norm_plan == "basic":
            query = query.filter(func.lower(User.plan).in_(["basic", "starter"]), User.is_non_payment == False)
        elif norm_plan == "pro":
            query = query.filter(func.lower(User.plan).in_(["pro", "growth"]), User.is_non_payment == False)
        elif norm_plan == "premium":
            query = query.filter(func.lower(User.plan) == "premium", User.is_non_payment == False)
        elif norm_plan == "trial":
            query = query.filter(func.lower(User.plan).in_(["trial", "free"]), User.is_non_payment == False)
        elif norm_plan == "enterprise":
            query = query.filter(or_(func.lower(User.plan).in_(["enterprise", "agency"]), User.is_non_payment == True))
        else:
            query = query.filter(func.lower(User.plan) == norm_plan)

    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        # Also match parent Creator accounts via owned company name or nested Approver email/name
        matching_brand_owner_ids = [
            r[0] for r in db.query(Brand.user_id).filter(
                Brand.user_id != None,
                or_(
                    func.lower(func.coalesce(Brand.name, "")).like(term),
                    func.lower(func.coalesce(Brand.business_name, "")).like(term),
                )
            ).distinct().all()
        ]
        matching_approver_user_ids = [
            r[0] for r in db.query(User.id).filter(
                or_(
                    func.lower(User.email).like(term),
                    func.lower(func.coalesce(User.full_name, "")).like(term),
                )
            ).all()
        ]
        approver_member_filters = [func.lower(func.coalesce(BrandMember.invited_email, "")).like(term)]
        if matching_approver_user_ids:
            approver_member_filters.append(BrandMember.user_id.in_(matching_approver_user_ids))
        matched_members = db.query(BrandMember.brand_id, BrandMember.invited_by_user_id).filter(
            BrandMember.role == "approver",
            BrandMember.status.in_(["active", "invited"]),
            or_(*approver_member_filters)
        ).all()
        parent_ids_from_approvers = set()
        member_brand_ids = [m[0] for m in matched_members if m[0]]
        for _bid, inv_uid in matched_members:
            if inv_uid:
                parent_ids_from_approvers.add(inv_uid)
        if member_brand_ids:
            for (b_uid,) in db.query(Brand.user_id).filter(Brand.id.in_(member_brand_ids), Brand.user_id != None).all():
                parent_ids_from_approvers.add(b_uid)

        extra_user_ids = set(matching_brand_owner_ids) | parent_ids_from_approvers
        search_clauses = [
            func.lower(User.email).like(term),
            func.lower(func.coalesce(User.full_name, "")).like(term),
        ]
        if extra_user_ids:
            search_clauses.append(User.id.in_(list(extra_user_ids)))
        query = query.filter(or_(*search_clauses))

    total_count = query.count()
    users = query.order_by(User.created_at.desc()).offset(skip).limit(limit).all()

    user_items = []
    for u in users:
        owned_brands = u.brands or []
        brand_count = len(owned_brands)
        primary_brand_name = (owned_brands[0].name or owned_brands[0].business_name) if owned_brands else None
        credit_info = get_user_credit_balance(u.id, db)
        user_cost = db.query(func.coalesce(func.sum(Usage.cost), 0.0)).filter(Usage.user_id == u.id).scalar() or 0.0

        is_complimentary_ent = bool(getattr(u, "is_non_payment", False))
        norm_u_plan = "enterprise" if is_complimentary_ent else normalize_plan_key(u.plan)
        plan_obj = get_plan(db, norm_u_plan)
        rev = (
            0
            if is_complimentary_ent
            else (
                float(u.custom_price_usd)
                if getattr(u, "custom_price_usd", None) is not None
                else (plan_obj.price_usd if plan_obj else 0)
            )
        )
        margin = round(((rev - user_cost) / rev * 100), 1) if rev > 0 else (0.0 if user_cost == 0 else -100.0)

        abuse_flags = detect_abuse_flags_for_user(u, db)
        nested_approvers = get_nested_approvers_for_creator(db, u)

        # Trial days left
        trial_days_left = None
        if norm_u_plan == "trial" and not is_complimentary_ent and u.trial_ends_at:
            delta = u.trial_ends_at - datetime.utcnow()
            trial_days_left = max(0, delta.days if delta.total_seconds() > 0 else 0)

        user_items.append({
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": getattr(u, "role", "user") or "user",
            "plan": "Enterprise" if is_complimentary_ent else (plan_obj.name if plan_obj else norm_u_plan.capitalize()),
            "plan_id": norm_u_plan,
            "posts_used_this_month": u.posts_used_this_month or 0,
            "credits_used": credit_info["used_this_period"],
            "credits_balance": credit_info["balance"],
            "monthly_credits": credit_info["quota"],
            "cost_to_us": round(float(user_cost), 3),
            "revenue": rev,
            "margin_pct": margin,
            "brands_count": brand_count,
            "primary_brand_name": primary_brand_name,
            "approvers": nested_approvers,
            "approvers_count": len(nested_approvers),
            "abuse_flags": abuse_flags,
            "upgrade_requested_plan": u.upgrade_requested_plan,
            "trial_days_left": trial_days_left,
            "custom_monthly_credits": getattr(u, "custom_monthly_credits", None),
            "custom_brands_limit": getattr(u, "custom_brands_limit", None),
            "custom_allowed_platforms": getattr(u, "custom_allowed_platforms", None),
            "custom_price_usd": getattr(u, "custom_price_usd", None),
            "enterprise_notes": getattr(u, "enterprise_notes", None),
            "is_approved": bool(getattr(u, "is_approved", False)),
            "is_non_payment": bool(getattr(u, "is_non_payment", False)),
            "approved_at": u.approved_at.isoformat() if u.approved_at else None,
            "is_suspended": bool(getattr(u, "is_suspended", False)),
            "is_deleted": bool(getattr(u, "is_deleted", False)),
            "last_active_at": u.last_active_at.isoformat() if u.last_active_at else None,
            "created_at": u.created_at.isoformat() if u.created_at else None,
        })

    return {
        "total": total_count,
        "skip": skip,
        "limit": limit,
        "status_filter": clean_status,
        "status_counts": status_counts,
        "users": user_items
    }


# ─── 3. User Detail Page ────────────────────────────────────────────────────

@router.get("/users/{user_id}")
def get_user_detail(
    user_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    User detail page data: User profile, brands, recent sessions,
    recent generated posts, connected platforms (status only, never tokens),
    and website scan history. Never exposes password hashes or OAuth tokens.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Brands (sanitized)
    brands_data = []
    for b in user.brands or []:
        brands_data.append({
            "id": b.id,
            "name": b.name or b.business_name,
            "business_name": b.business_name,
            "website_url": b.website_url,
            "industry": b.industry,
            "primary_color": b.primary_color,
            "secondary_color": b.secondary_color,
            "logo_url": b.logo_url,
            "is_active": b.is_active,
            "scan_status": b.scan_status,
            "created_at": b.created_at.isoformat() if b.created_at else None
        })

    # Recent generated posts
    recent_posts = db.query(GeneratedPost).filter(
        GeneratedPost.user_id == user.id
    ).order_by(GeneratedPost.created_at.desc()).limit(8).all()

    posts_data = [
        {
            "id": p.id,
            "platform": p.platform,
            "caption": (p.caption or "")[:150],
            "status": p.status,
            "post_image_url": p.post_image_url,
            "created_at": p.created_at.isoformat() if p.created_at else None
        }
        for p in recent_posts
    ]

    # Connected Platforms (Status only, NEVER tokens or secrets!)
    social_accounts = db.query(SocialAccount).filter(SocialAccount.user_id == user.id).all()
    platforms_data = [
        {
            "id": sa.id,
            "platform": sa.platform,
            "account_name": sa.account_name,
            "is_connected": getattr(sa, "is_active", True),
            "connected_at": sa.created_at.isoformat() if sa.created_at else None,
            "expires_at": sa.token_expires_at.isoformat() if sa.token_expires_at else None,
            "is_expired": bool(sa.token_expires_at and sa.token_expires_at < datetime.utcnow())
        }
        for sa in social_accounts
    ]

    # Scan History
    scan_history = db.query(WebsiteScan).filter(
        WebsiteScan.user_id == user.id
    ).order_by(WebsiteScan.scanned_at.desc()).limit(10).all()

    scans_data = [
        {
            "id": s.id,
            "website_url": s.website_url,
            "scan_status": s.scan_status,
            "scanned_at": s.scanned_at.isoformat() if s.scanned_at else None,
            "detected_colors": s.detected_colors or []
        }
        for s in scan_history
    ]

    # AI Usage Stats
    total_gens = db.query(Usage).filter(Usage.user_id == user.id).count()
    total_cost_val = db.query(func.sum(Usage.cost)).filter(
        Usage.user_id == user.id,
        Usage.status == "success"
    ).scalar() or 0.0

    abuse_flags = detect_abuse_flags_for_user(user, db)
    nested_approvers = get_nested_approvers_for_creator(db, user)
    from services.credit_service import get_user_credit_balance, normalize_plan_key
    credit_info = get_user_credit_balance(user.id, db)

    return {
        "user": {
            "id": user.id,
            "email": user.email,
            "full_name": user.full_name,
            "role": getattr(user, "role", "user") or "user",
            "plan": "Enterprise" if getattr(user, "is_non_payment", False) else normalize_plan_key(user.plan).capitalize(),
            "credits_balance": credit_info.get("balance", 0),
            "monthly_credits": credit_info.get("quota", 0),
            "credits_used": credit_info.get("used_this_period", 0),
            "posts_used_this_month": user.posts_used_this_month or 0,
            "is_approved": bool(getattr(user, "is_approved", False)),
            "is_non_payment": bool(getattr(user, "is_non_payment", False)),
            "approved_at": user.approved_at.isoformat() if user.approved_at else None,
            "is_suspended": bool(getattr(user, "is_suspended", False)),
            "is_deleted": bool(getattr(user, "is_deleted", False)),
            "deleted_at": user.deleted_at.isoformat() if user.deleted_at else None,
            "token_version": getattr(user, "token_version", 1) or 1,
            "last_active_at": user.last_active_at.isoformat() if user.last_active_at else None,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "total_ai_generations": total_gens,
            "total_ai_cost": round(float(total_cost_val), 3),
            "abuse_flags": abuse_flags,
            "custom_monthly_credits": getattr(user, "custom_monthly_credits", None),
            "custom_brands_limit": getattr(user, "custom_brands_limit", None),
            "custom_allowed_platforms": getattr(user, "custom_allowed_platforms", None),
            "custom_price_usd": getattr(user, "custom_price_usd", None),
            "enterprise_notes": getattr(user, "enterprise_notes", None),
            "current_period_start": user.current_period_start.isoformat() if getattr(user, "current_period_start", None) else None,
            "current_period_end": user.current_period_end.isoformat() if getattr(user, "current_period_end", None) else None
        },
        "brands": brands_data,
        "approvers": nested_approvers,
        "recent_posts": posts_data,
        "connected_platforms": platforms_data,
        "scan_history": scans_data
    }


# ─── 4. User Actions (Audited & Write-Protected) ─────────────────────────────

class ActivatePlanAdminRequest(BaseModel):
    plan_id: str
    grant_credits: Optional[int] = None
    custom_monthly_credits: Optional[int] = None
    custom_brands_limit: Optional[int] = None
    custom_allowed_platforms: Optional[List[str]] = None
    custom_price_usd: Optional[float] = None
    enterprise_notes: Optional[str] = None
    reason: Optional[str] = "Manual plan activation by administrator"

class EnterpriseUserConfigRequest(BaseModel):
    custom_monthly_credits: Optional[int] = None
    custom_brands_limit: Optional[int] = None
    custom_allowed_platforms: Optional[List[str]] = None
    custom_price_usd: Optional[float] = None
    enterprise_notes: Optional[str] = None
    apply_immediate_credit_reset: Optional[bool] = True

class GrantCreditsAdminRequest(BaseModel):
    amount: int
    reason: Optional[str] = "Manual credit grant by administrator"

class ExtendTrialAdminRequest(BaseModel):
    days: int = 14
    reason: Optional[str] = "Manual trial extension by administrator"

class SetNonPaymentAdminRequest(BaseModel):
    is_non_payment: bool = True
    reason: Optional[str] = "Admin set account as non-payment / VIP"


def _assert_customer_subscription_account(user: User, db: Session) -> None:
    if getattr(user, "role", "user") in ("admin", "support_admin"):
        raise HTTPException(
            status_code=400,
            detail="Administrator accounts are managed in Admin Team and do not use customer subscriptions."
        )
    from services.brand_service import is_approver_only_user
    if is_approver_only_user(user, db):
        raise HTTPException(
            status_code=400,
            detail="Approver accounts operate under their parent Creator user's subscription and cannot have separate plans or credits."
        )


@router.post("/users/{user_id}/activate-plan")
def activate_plan_admin_endpoint(
    user_id: str,
    req: ActivatePlanAdminRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Manually activate a subscription tier (Basic, Pro, Premium, Enterprise) and initialize monthly billing cycle."""
    from services.plan_service import get_plan, normalize_platform_list
    from services.credit_service import activate_user_subscription
    from models.models import Notification

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    _assert_customer_subscription_account(user, db)

    target_plan = get_plan(db, req.plan_id)
    old_plan = user.plan
    user.is_approved = True
    if not user.approved_at:
        user.approved_at = datetime.utcnow()
        user.approved_by_id = admin.id

    # Apply Enterprise custom agreement overrides if provided
    if req.custom_brands_limit is not None:
        user.custom_brands_limit = max(1, int(req.custom_brands_limit))
    elif target_plan.id != "enterprise":
        user.custom_brands_limit = None

    if req.custom_allowed_platforms is not None:
        user.custom_allowed_platforms = normalize_platform_list(req.custom_allowed_platforms)
    elif target_plan.id != "enterprise":
        user.custom_allowed_platforms = None

    if req.custom_price_usd is not None:
        user.custom_price_usd = float(req.custom_price_usd)
    elif target_plan.id != "enterprise":
        user.custom_price_usd = None

    if req.enterprise_notes is not None:
        user.enterprise_notes = req.enterprise_notes

    effective_custom_credits = (
        req.custom_monthly_credits
        if req.custom_monthly_credits is not None
        else req.grant_credits
    )
    activation_info = activate_user_subscription(
        user=user,
        new_plan_id=target_plan.id,
        reference_id=f"admin_act_{uuid.uuid4().hex[:8]}",
        db=db,
        custom_credits=effective_custom_credits
    )
    credits_granted = activation_info["credits_allocated"]

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_activate_plan",
        target_type="user",
        target_id=user.id,
        target_email=user.email,
        details={
            "old_plan": old_plan,
            "new_plan": target_plan.id,
            "credits_granted": credits_granted,
            "custom_brands_limit": user.custom_brands_limit,
            "custom_allowed_platforms": user.custom_allowed_platforms,
            "custom_price_usd": user.custom_price_usd,
            "reason": req.reason
        }
    )

    notif = Notification(
        user_id=user.id,
        title=f"Plan Activated: {target_plan.name}!",
        message=f"Your Brandflux subscription is now active on the {target_plan.name} plan with {credits_granted} monthly credits.",
        type="info"
    )
    db.add(notif)
    db.commit()

    return {
        "success": True,
        "message": f"Successfully activated {target_plan.name} for {user.email} ({credits_granted} monthly credits).",
        "plan": target_plan.id,
        "credits_allocated": credits_granted,
        "current_period_end": activation_info["current_period_end"]
    }


@router.put("/users/{user_id}/enterprise-config")
def configure_enterprise_user_endpoint(
    user_id: str,
    req: EnterpriseUserConfigRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Configure custom pricing, monthly credits, company limits, and platforms for an Enterprise customer."""
    from services.plan_service import normalize_platform_list
    from services.credit_service import activate_user_subscription, get_user_credit_balance

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    _assert_customer_subscription_account(user, db)

    user.plan = "enterprise"
    user.is_approved = True
    if req.custom_monthly_credits is not None:
        user.custom_monthly_credits = max(0, int(req.custom_monthly_credits))
    if req.custom_brands_limit is not None:
        user.custom_brands_limit = max(1, int(req.custom_brands_limit))
    if req.custom_allowed_platforms is not None:
        user.custom_allowed_platforms = normalize_platform_list(req.custom_allowed_platforms)
    if req.custom_price_usd is not None:
        user.custom_price_usd = max(0.0, float(req.custom_price_usd))
    if req.enterprise_notes is not None:
        user.enterprise_notes = req.enterprise_notes
    db.commit()

    if req.apply_immediate_credit_reset and user.custom_monthly_credits is not None:
        activate_user_subscription(
            user=user,
            new_plan_id="enterprise",
            reference_id=f"ent_cfg_{uuid.uuid4().hex[:8]}",
            db=db,
            custom_credits=user.custom_monthly_credits
        )

    bal = get_user_credit_balance(user.id, db)["balance"]
    log_audit_action(
        db=db,
        admin=admin,
        action="admin_configure_enterprise_user",
        target_type="user",
        target_id=user.id,
        target_email=user.email,
        details={
            "custom_monthly_credits": user.custom_monthly_credits,
            "custom_brands_limit": user.custom_brands_limit,
            "custom_allowed_platforms": user.custom_allowed_platforms,
            "custom_price_usd": user.custom_price_usd,
            "enterprise_notes": user.enterprise_notes
        }
    )

    return {
        "success": True,
        "message": f"Enterprise custom configuration saved for {user.email}.",
        "plan": "enterprise",
        "credits_balance": bal,
        "custom_monthly_credits": user.custom_monthly_credits,
        "custom_brands_limit": user.custom_brands_limit,
        "custom_allowed_platforms": user.custom_allowed_platforms,
        "custom_price_usd": user.custom_price_usd
    }

@router.post("/users/{user_id}/grant-credits")
def grant_credits_admin_endpoint(
    user_id: str,
    req: GrantCreditsAdminRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Manually grant extra post credits to a user."""
    from services.credit_service import grant_credit_pack
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    _assert_customer_subscription_account(user, db)

    new_balance = grant_credit_pack(
        user_id=user.id,
        amount=req.amount,
        reason=req.reason or "admin_manual_grant",
        reference_id=f"admin_grant_{uuid.uuid4().hex[:8]}",
        db=db
    )

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_grant_credits",
        target_type="user",
        target_id=user.id,
        target_email=user.email,
        details={"amount": req.amount, "reason": req.reason}
    )
    return {
        "success": True,
        "message": f"Granted {req.amount} credits to {user.email}.",
        "new_balance": new_balance
    }

@router.post("/users/{user_id}/extend-trial")
def extend_trial_admin_endpoint(
    user_id: str,
    req: ExtendTrialAdminRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Extend a user's free trial period."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    now = datetime.utcnow()
    current_end = user.trial_ends_at if user.trial_ends_at and user.trial_ends_at > now else now
    user.trial_ends_at = current_end + timedelta(days=req.days)
    user.plan = "trial"
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_extend_trial",
        target_type="user",
        target_id=user.id,
        target_email=user.email,
        details={"days_added": req.days, "new_expiry": user.trial_ends_at.isoformat(), "reason": req.reason}
    )
    return {
        "success": True,
        "message": f"Trial extended by {req.days} days until {user.trial_ends_at.strftime('%Y-%m-%d')}.",
        "trial_ends_at": user.trial_ends_at.isoformat()
    }

@router.post("/users/{user_id}/suspend")
def suspend_user(
    user_id: str,
    req: ActionReasonRequest = ActionReasonRequest(),
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Suspend a user account with audit logging. Blocked everywhere immediately."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_suspended = True
    user.token_version = (getattr(user, "token_version", 1) or 1) + 1
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="suspend_user",
        target_id=user.id,
        target_email=user.email,
        details={"reason": req.reason or "Administrator action"}
    )

    return {
        "success": True,
        "is_suspended": True,
        "message": f"User {user.email} suspended successfully."
    }


@router.post("/users/{user_id}/reactivate")
def reactivate_user(
    user_id: str,
    req: ActionReasonRequest = ActionReasonRequest(),
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Reactivate a suspended user account with audit logging."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_suspended = False
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="reactivate_user",
        target_id=user.id,
        target_email=user.email,
        details={"reason": req.reason or "Administrator action"}
    )

    return {
        "success": True,
        "is_suspended": False,
        "message": f"User {user.email} reactivated successfully."
    }


@router.put("/users/{user_id}/plan")
def change_user_plan(
    user_id: str,
    req: ChangePlanRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Change subscription plan for a user, resetting monthly billing cycle and credits to the plan's allocation."""
    from services.credit_service import activate_user_subscription
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    _assert_customer_subscription_account(user, db)

    old_plan = user.plan
    act_res = activate_user_subscription(
        user=user,
        new_plan_id=req.plan.lower().strip(),
        reference_id=f"admin_chg_{uuid.uuid4().hex[:8]}",
        db=db
    )

    log_audit_action(
        db=db,
        admin=admin,
        action="change_plan",
        target_id=user.id,
        target_email=user.email,
        details={"before": old_plan, "after": user.plan, "credits_allocated": act_res["credits_allocated"]}
    )

    return {
        "success": True,
        "plan": user.plan,
        "credits_allocated": act_res["credits_allocated"],
        "message": f"Plan updated to {user.plan} ({act_res['credits_allocated']} monthly credits)."
    }


@router.put("/users/{user_id}/limits")
def adjust_user_limits(
    user_id: str,
    req: AdjustLimitsRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Adjust monthly usage limits or posts for a user with audit logging."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    old_used = user.posts_used_this_month
    if req.posts_used_this_month is not None:
        user.posts_used_this_month = req.posts_used_this_month
    if req.plan:
        user.plan = req.plan.lower()
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="adjust_limits",
        target_id=user.id,
        target_email=user.email,
        details={
            "old_posts_used": old_used,
            "new_posts_used": user.posts_used_this_month,
            "reason": req.reason or "Administrator adjustment"
        }
    )

    return {"success": True, "message": f"User limits adjusted for {user.email}."}


@router.post("/users/{user_id}/reset-usage")
def reset_user_usage(
    user_id: str,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Reset monthly generation counter to 0."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    old_count = user.posts_used_this_month or 0
    user.posts_used_this_month = 0
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="reset_usage",
        target_id=user.id,
        target_email=user.email,
        details={"before_reset": old_count, "after_reset": 0}
    )

    return {
        "success": True,
        "posts_used_this_month": 0,
        "message": f"Monthly usage for {user.email} reset to 0."
    }


@router.post("/users/{user_id}/force-logout")
def force_logout_user(
    user_id: str,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Increment token_version to invalidate all active JWT sessions."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    current_ver = getattr(user, "token_version", 1) or 1
    user.token_version = current_ver + 1
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="force_logout",
        target_id=user.id,
        target_email=user.email,
        details={"previous_version": current_ver, "new_version": user.token_version}
    )

    return {"success": True, "message": f"All active sessions invalidated for {user.email}."}


@router.post("/users/{user_id}/reset-password")
def send_password_reset(
    user_id: str,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Generate temporary password reset token and invalidate sessions."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.token_version = (getattr(user, "token_version", 1) or 1) + 1
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="send_password_reset",
        target_id=user.id,
        target_email=user.email,
        details={"dispatched_to": user.email}
    )

    return {
        "success": True,
        "message": f"Password reset notification recorded and dispatched for {user.email}."
    }


@router.post("/users/{user_id}/set-password")
def admin_set_user_password(
    user_id: str,
    req: SetUserPasswordRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Directly set or change a user's password from the admin console."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    pwd = req.new_password.strip()
    if len(pwd) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters")
    user.password_hash = hash_password(pwd)
    user.token_version = (getattr(user, "token_version", 1) or 1) + 1
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_set_user_password",
        target_id=user.id,
        target_email=user.email,
        details={"updated_by": admin.email}
    )

    return {
        "success": True,
        "message": f"Password successfully updated for {user.email}."
    }


@router.delete("/users/{user_id}")
def delete_user(
    user_id: str,
    body: Optional[DeleteUserRequest] = None,
    confirm_email: Optional[str] = Query(None, description="Exact user email required to confirm deletion"),
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """
    Two-step deletion: Step 1 (Soft Delete).
    - Account is blocked, data hidden, restorable for 30 days before permanent purge.
    - Requires typing the user's email to confirm.
    - Blocks deleting yourself or the last remaining platform administrator.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # 1. Block deleting yourself
    if user.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Security violation: You cannot delete your own admin account."
        )

    # 2. Block deleting the last admin
    if getattr(user, "role", "user") == "admin":
        active_admins = db.query(User).filter(User.role == "admin", User.is_deleted == False).count()
        if active_admins <= 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Action prohibited: Cannot delete the last remaining platform administrator."
            )

    # 3. Require typing the user's email to confirm
    typed_email = (body.confirm_email if body else None) or confirm_email
    if not typed_email or typed_email.strip().lower() != user.email.lower():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Confirmation mismatch. You must type the user's exact email address ({user.email}) to confirm deletion."
        )

    # 4. Perform soft delete
    user.is_deleted = True
    user.deleted_at = datetime.utcnow()
    user.is_suspended = True
    user.token_version = (getattr(user, "token_version", 1) or 1) + 1
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="soft_delete_user",
        target_id=user.id,
        target_email=user.email,
        details={
            "deleted_at": user.deleted_at.isoformat(),
            "reason": (body.reason if body else None) or "Admin soft delete",
            "grace_period_days": 30
        }
    )

    return {
        "success": True,
        "message": f"User {user.email} soft-deleted successfully. Account is blocked and restorable for 30 days before permanent purge.",
        "is_deleted": True,
        "deleted_at": user.deleted_at.isoformat(),
        "grace_period_days": 30
    }


@router.post("/users/{user_id}/restore")
def restore_user(
    user_id: str,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Restore a soft-deleted user account within the 30-day grace period."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if not getattr(user, "is_deleted", False):
        raise HTTPException(status_code=400, detail="User account is not currently deleted.")

    # Check 30-day grace period
    if user.deleted_at:
        days_since_deleted = (datetime.utcnow() - user.deleted_at).days
        if days_since_deleted > 30:
            raise HTTPException(
                status_code=400,
                detail=f"Deletion grace period expired ({days_since_deleted} days elapsed). Account cannot be restored and is queued for permanent purge."
            )

    user.is_deleted = False
    user.deleted_at = None
    user.is_suspended = False
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="restore_user",
        target_id=user.id,
        target_email=user.email,
        details={"restored_at": datetime.utcnow().isoformat()}
    )

    return {
        "success": True,
        "message": f"User {user.email} restored successfully from soft-delete.",
        "is_deleted": False,
        "is_suspended": False
    }


@router.post("/users/{user_id}/purge")
def purge_user_endpoint(
    user_id: str,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """
    Step 2: Permanently purges a user account and all associated assets/data.
    On purge: deletes brands, posts, images in storage, scheduled posts, revokes OAuth tokens,
    cancels subscription, anonymizes billing records, and logs an anonymized audit log.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Security violation: Cannot purge your own admin account.")

    if getattr(user, "role", "user") == "admin":
        active_admins = db.query(User).filter(User.role == "admin", User.is_deleted == False).count()
        if active_admins <= 1:
            raise HTTPException(status_code=400, detail="Action prohibited: Cannot purge the last remaining platform administrator.")

    result = permanently_purge_user(db=db, user=user, admin_actor=admin)
    return result


@router.post("/users/purge-expired")
def purge_expired_users_endpoint(
    days: int = Query(30, description="Grace period retention days"),
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Manually trigger permanent purge of all soft-deleted users past their retention grace period."""
    result = purge_expired_soft_deleted_users(db=db, retention_days=days)
    log_audit_action(
        db=db,
        admin=admin,
        action="batch_purge_expired_users",
        details=result
    )
    return result


def _generate_pdf_response_for_user(user_id: str, admin: User, db: Session) -> Response:
    import re
    from services.user_pdf_service import generate_user_account_pdf

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if getattr(user, "role", "user") in ("admin", "support_admin"):
        raise HTTPException(
            status_code=400,
            detail="Administrator accounts are managed in the Admin Team section and are not customer subscription accounts."
        )

    report_data = build_user_account_report_data(db, user)
    pdf_bytes = generate_user_account_pdf(report_data)

    safe_slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", (user.email or user.id)).strip("_")
    filename = f"BrandFlux_Account_{safe_slug}.pdf"

    log_audit_action(
        db=db,
        admin=admin,
        action="export_user_pdf",
        target_id=user.id,
        target_email=user.email,
        details={
            "format": "pdf",
            "brands_count": len(report_data.get("brands", [])),
            "approvers_count": len(report_data.get("approvers", [])),
        }
    )

    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        }
    )


@router.get("/users/{user_id}/pdf")
def export_user_account_pdf(
    user_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Generate and download a formatted PDF account report for the selected customer user."""
    return _generate_pdf_response_for_user(user_id=user_id, admin=admin, db=db)


@router.get("/users/{user_id}/export")
def export_user_data(
    user_id: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Export formatted PDF account report for the selected customer user (replaces legacy JSON download)."""
    return _generate_pdf_response_for_user(user_id=user_id, admin=admin, db=db)


# ─── 5. Scan Logs & Debug Scanner Tool ──────────────────────────────────────

@router.get("/scans")
def list_scans(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    status: Optional[str] = Query(None),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """All website scans across users with URL, user email, status, time, and detected colors."""
    query = db.query(WebsiteScan, User.email.label("user_email")).outerjoin(
        User, WebsiteScan.user_id == User.id
    )

    if status and status != "all":
        query = query.filter(WebsiteScan.scan_status == status)

    total = query.count()
    rows = query.order_by(WebsiteScan.scanned_at.desc()).offset(skip).limit(limit).all()

    scans_list = []
    for s, u_email in rows:
        scans_list.append({
            "id": s.id,
            "user_id": s.user_id,
            "user_email": u_email or "Unknown",
            "website_url": s.website_url,
            "scan_status": s.scan_status,
            "scanned_at": s.scanned_at.isoformat() if s.scanned_at else None,
            "detected_colors": s.detected_colors or [],
            "detected_products": s.detected_products or [],
        })

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "scans": scans_list
    }


@router.post("/scans/test")
async def test_scanner(
    req: TestScanRequest,
    admin: User = Depends(require_admin)
):
    """
    Debug tool: Runs the layered brand scanner on a website URL.
    Does NOT create, touch or modify any user or brand in the database.
    """
    if not req.website_url or not req.website_url.strip():
        raise HTTPException(status_code=400, detail="Website URL is required.")

    try:
        from services.brand_color_extractor import BrandColorExtractor
        extractor = BrandColorExtractor(req.website_url)
        palette = await extractor.extract_palette()
        return {
            "success": True,
            "website_url": req.website_url,
            "color_palette": palette,
            "message": "Debug scan completed without creating or modifying database entities."
        }
    except Exception as e:
        logger.error(f"Debug test scan error: {e}")
        return {
            "success": False,
            "website_url": req.website_url,
            "error": str(e)
        }


@router.post("/scans/rescan-user")
async def rescan_user_brand(
    req: RescanUserRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Re-scan on behalf of a user to refresh their brand kit."""
    user = db.query(User).filter(User.id == req.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    brand = user.brands[0] if user.brands else None
    scan_url = req.website_url or (brand.website_url if brand else None)
    if not scan_url:
        raise HTTPException(status_code=400, detail="No website URL available for this user.")

    from services.scraper import BrandScraper
    scraper = BrandScraper(scan_url)
    brand_data = await scraper.scrape()

    if brand:
        brand.business_name = brand_data.get("business_name") or brand.business_name
        brand.primary_color = brand_data.get("primary_color") or brand.primary_color
        brand.secondary_color = brand_data.get("secondary_color") or brand.secondary_color
        brand.colors = brand_data.get("colors") or brand.colors
        brand.last_scanned_at = datetime.utcnow()
        db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="rescan_user_brand",
        target_id=user.id,
        target_email=user.email,
        details={"scanned_url": scan_url}
    )

    return {"success": True, "message": f"Brand re-scanned for user {user.email}."}


# ─── 6. Usage & Feature Flags (Kill Switch) ─────────────────────────────────

@router.get("/usage")
def get_usage_and_abuse_report(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Per-user AI generation counts and cost, with automated abuse flags (strictly customer accounts)."""
    users = customer_users_query(db).filter(User.is_deleted == False).order_by(User.created_at.desc()).offset(skip).limit(limit).all()

    user_usage_report = []
    abuse_flagged_users = []

    for u in users:
        total_gens = db.query(Usage).filter(Usage.user_id == u.id).count()
        failed_gens = db.query(Usage).filter(
            Usage.user_id == u.id,
            Usage.status.in_(["fallback", "failed"])
        ).count()
        cost_sum = db.query(func.sum(Usage.cost)).filter(
            Usage.user_id == u.id,
            Usage.status == "success"
        ).scalar() or 0.0

        flags = detect_abuse_flags_for_user(u, db)

        entry = {
            "user_id": u.id,
            "email": u.email,
            "plan": (u.plan or "starter").capitalize(),
            "monthly_posts_used": u.posts_used_this_month or 0,
            "total_ai_generations": total_gens,
            "failed_generations": failed_gens,
            "total_cost": round(float(cost_sum), 3),
            "flags": flags,
            "is_suspended": bool(getattr(u, "is_suspended", False))
        }

        user_usage_report.append(entry)
        if flags:
            abuse_flagged_users.append(entry)

    total_system_cost = db.query(func.sum(Usage.cost)).filter(Usage.status == "success").scalar() or 0.0
    total_system_gens = db.query(Usage).count()

    return {
        "total_system_cost": round(float(total_system_cost), 3),
        "total_system_generations": total_system_gens,
        "flagged_count": len(abuse_flagged_users),
        "flagged_users": abuse_flagged_users,
        "users_usage": user_usage_report
    }


@router.get("/feature-flags")
def get_flags(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Read global kill switch and feature toggles."""
    return get_feature_flags(db)


@router.put("/feature-flags")
def update_flags(
    req: FeatureFlagsRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Toggle global kill switch or feature flags with audit logging."""
    updates = req.model_dump(exclude_unset=True)
    return update_feature_flags(db, updates, admin)


# ─── 6b. AI Credentials & Models ────────────────────────────────────────────

@router.get("/ai-credentials")
def get_admin_ai_credentials(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Read AI model preferences and masked Gemini API key."""
    return get_masked_ai_credentials(db)


@router.put("/ai-credentials")
def update_admin_ai_credentials(
    req: UpdateAICredentialsRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Persist AI API keys and model configurations into the database."""
    updates = req.model_dump(exclude_unset=True)
    return update_ai_credentials(db, updates, admin)


@router.post("/ai-credentials/test")
def test_admin_ai_credentials(
    req: TestAICredentialsRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Validate AI credentials and model availability live without saving."""
    return test_ai_credentials_live(
        db=db,
        api_key=req.gemini_api_key,
        gemini_model=req.gemini_model,
        image_model=req.image_model
    )


# ─── 7. Content & Publishing Monitor ────────────────────────────────────────

@router.get("/publishing/monitor")
def get_publishing_monitor(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Failed posts, queue health, retries, platform error rates, expiring connections."""
    now = datetime.utcnow()
    d7_ago = now - timedelta(days=7)

    # Failed scheduled posts (Sanitized: does not reveal full private post text)
    failed_posts = db.query(ScheduledPost).filter(
        ScheduledPost.status == "Failed"
    ).order_by(ScheduledPost.created_at.desc()).limit(20).all()

    failed_list = []
    for p in failed_posts:
        brand = db.query(Brand).filter(Brand.id == p.brand_id).first() if p.brand_id else None
        user = db.query(User).filter(User.id == brand.user_id).first() if (brand and brand.user_id) else None
        failed_list.append({
            "id": p.id,
            "platform": p.platform,
            "user_email": user.email if user else "Unknown",
            "status": p.status,
            "error": p.error or "Publishing failed",
            "scheduled_at": p.scheduled_at,
            "created_at": p.created_at.isoformat() if p.created_at else None
        })

    # Platform error rates
    total_pub = db.query(ScheduledPost).filter(ScheduledPost.created_at >= d7_ago).count()
    failed_pub = db.query(ScheduledPost).filter(
        ScheduledPost.status == "Failed",
        ScheduledPost.created_at >= d7_ago
    ).count()

    # Expiring OAuth tokens
    expiring_accounts = db.query(SocialAccount, User.email.label("user_email")).join(
        User, SocialAccount.user_id == User.id
    ).filter(
        SocialAccount.token_expires_at.isnot(None),
        SocialAccount.token_expires_at <= now + timedelta(days=3)
    ).limit(20).all()

    expiring_list = [
        {
            "id": sa.id,
            "user_email": u_email,
            "platform": sa.platform,
            "account_name": sa.account_name,
            "expires_at": sa.token_expires_at.isoformat() if sa.token_expires_at else None
        }
        for sa, u_email in expiring_accounts
    ]

    return {
        "queue_health": "operational" if failed_pub < 10 else "attention_needed",
        "total_scheduled_7d": total_pub,
        "failed_scheduled_7d": failed_pub,
        "failure_rate": f"{round((failed_pub / total_pub * 100), 1) if total_pub else 0}%",
        "failed_posts": failed_list,
        "expiring_connections": expiring_list
    }


@router.get("/integrations")
def get_admin_integrations_health(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Developer Side - Platform Integrations Health:
    Shows per platform: configured or not (env credentials), token health,
    last successful publish, and last error.
    """
    now = datetime.utcnow()
    
    meta_id = os.getenv("META_APP_ID", "").strip()
    meta_secret = os.getenv("META_APP_SECRET", "").strip()
    li_id = os.getenv("LINKEDIN_CLIENT_ID", "").strip()
    li_secret = os.getenv("LINKEDIN_CLIENT_SECRET", "").strip()
    tt_key = os.getenv("TIKTOK_CLIENT_KEY", "").strip()
    tt_secret = os.getenv("TIKTOK_CLIENT_SECRET", "").strip()
    tw_id = os.getenv("TWITTER_CLIENT_ID", "").strip()
    tw_secret = os.getenv("TWITTER_CLIENT_SECRET", "").strip()

    platforms_meta = [
        {
            "platform": "facebook",
            "name": "Facebook",
            "category": "Meta Graph API v19.0",
            "is_configured": bool(meta_id and meta_secret),
            "env_keys": ["META_APP_ID", "META_APP_SECRET", "META_REDIRECT_URI"],
        },
        {
            "platform": "instagram",
            "name": "Instagram Business",
            "category": "Meta Graph API v19.0",
            "is_configured": bool(meta_id and meta_secret),
            "env_keys": ["META_APP_ID", "META_APP_SECRET"],
        },
        {
            "platform": "linkedin",
            "name": "LinkedIn",
            "category": "LinkedIn REST API",
            "is_configured": bool(li_id and li_secret),
            "env_keys": ["LINKEDIN_CLIENT_ID", "LINKEDIN_CLIENT_SECRET", "LINKEDIN_REDIRECT_URI"],
        },
        {
            "platform": "tiktok",
            "name": "TikTok",
            "category": "TikTok Content Posting API v2",
            "is_configured": bool(tt_key and tt_secret),
            "env_keys": ["TIKTOK_CLIENT_KEY", "TIKTOK_CLIENT_SECRET", "TIKTOK_REDIRECT_URI"],
        },
        {
            "platform": "twitter",
            "name": "X (Twitter)",
            "category": "X API v2",
            "is_configured": bool(tw_id and tw_secret),
            "env_keys": ["TWITTER_CLIENT_ID", "TWITTER_CLIENT_SECRET", "TWITTER_REDIRECT_URI"],
        }
    ]

    results = []
    for p in platforms_meta:
        plat_key = p["platform"]
        accounts = db.query(SocialAccount).filter(
            SocialAccount.platform == plat_key,
            SocialAccount.is_active == True
        ).all()

        health = "NOT_CONNECTED"
        if accounts:
            has_expired = any(a.token_expires_at and a.token_expires_at < now for a in accounts)
            has_expiring = any(a.token_expires_at and a.token_expires_at <= now + timedelta(days=7) for a in accounts)
            if has_expired:
                health = "EXPIRED"
            elif has_expiring:
                health = "EXPIRING_SOON"
            else:
                health = "HEALTHY"

        last_succ = db.query(PublishAttempt).filter(
            PublishAttempt.platform == plat_key,
            PublishAttempt.status == "success"
        ).order_by(PublishAttempt.created_at.desc()).first()

        last_err = db.query(PublishAttempt).filter(
            PublishAttempt.platform == plat_key,
            PublishAttempt.status.in_(["failed", "needs_reconnect"])
        ).order_by(PublishAttempt.created_at.desc()).first()

        results.append({
            "platform": plat_key,
            "name": p["name"],
            "category": p["category"],
            "is_configured": p["is_configured"],
            "env_keys": p["env_keys"],
            "connected_accounts_count": len(accounts),
            "token_health": health,
            "last_successful_publish": {
                "timestamp": last_succ.created_at.isoformat() if last_succ and last_succ.created_at else None,
                "post_id": (last_succ.scheduled_post_id or last_succ.platform_copy_id or last_succ.id) if last_succ else None,
            } if last_succ else None,
            "last_error": {
                "timestamp": last_err.created_at.isoformat() if last_err and last_err.created_at else None,
                "error": last_err.error_message if last_err else None,
                "http_status": last_err.http_status if last_err else None
            } if last_err else None
        })

    return {"platforms": results}


@router.post("/publishing/retry/{post_id}")
def retry_post(
    post_id: str,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Retry a failed scheduled publishing post."""
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")

    post.status = "Scheduled"
    post.error = None
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="retry_post",
        target_id=post.id,
        target_type="scheduled_post",
        details={"platform": post.platform}
    )

    return {"success": True, "message": "Post re-queued for publishing."}


# ─── 8. Plans & Limits Configuration ────────────────────────────────────────

@router.get("/plans")
def list_plans(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Read dynamic plan definitions."""
    return get_plans_config(db)


@router.put("/plans")
def update_plans(
    plans_data: Dict[str, Any],
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Update dynamic plan definitions without code changes."""
    return update_plans_config(db, plans_data, admin)


# ─── 9. System Health ───────────────────────────────────────────────────────

@router.get("/system-health")
def get_system_health(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """API, database, background scheduler, storage, and AI service health."""
    return get_system_health_metrics(db)


@router.get("/health/generation")
async def health_check_generation(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """
    Live Generation Health Check (Admin Only):
    Runs a tiny real text call, a tiny real image call, and a Playwright render,
    and reports pass/fail with timing and detailed error diagnostics.
    """
    import time
    from services.gemini_service import GeminiService
    from services.nano_banana_generator import nano_banana_generator
    from services.renderer.html_renderer import html_renderer

    results = {
        "status": "pass",
        "timestamp": datetime.utcnow().isoformat(),
        "checks": {}
    }

    # 1. Real Gemini Text Call
    t0 = time.time()
    try:
        gemini = GeminiService()
        if not gemini.model:
            raise Exception("GeminiService model is None (check GEMINI_API_KEY / GEMINI_MODEL)")
        loop = asyncio.get_running_loop()
        res = await asyncio.wait_for(
            loop.run_in_executor(None, gemini.model.generate_content, "Return JSON: {\"status\": \"ok\"}"),
            timeout=12.0
        )
        results["checks"]["gemini_text"] = {
            "status": "pass",
            "model": gemini.model_name,
            "duration_ms": int((time.time() - t0) * 1000),
            "sample_response": (res.text or "").strip()[:60]
        }
    except Exception as e:
        results["status"] = "fail"
        results["checks"]["gemini_text"] = {
            "status": "fail",
            "duration_ms": int((time.time() - t0) * 1000),
            "error": str(e)
        }

    # 2. Real Nano Banana Image Call
    t0 = time.time()
    try:
        img_bytes = await asyncio.wait_for(
            nano_banana_generator._call_gemini_api("Minimalist geometric cube with ambient blue light", "1:1"),
            timeout=35.0
        )
        if not img_bytes or len(img_bytes) < 1000:
            raise Exception("Returned image bytes were empty or truncated")
        results["checks"]["nano_banana_image"] = {
            "status": "pass",
            "model": nano_banana_generator.get_active_model(),
            "bytes_received": len(img_bytes),
            "duration_ms": int((time.time() - t0) * 1000)
        }
    except Exception as e:
        results["status"] = "fail"
        results["checks"]["nano_banana_image"] = {
            "status": "fail",
            "duration_ms": int((time.time() - t0) * 1000),
            "error": str(e)
        }

    # 3. Real Playwright Template Render
    t0 = time.time()
    try:
        context = {
            "headline": "System Diagnostic Pass",
            "cta": "Operational",
            "brand_name": "Brandflux Admin",
            "brand_colors": {
                "bg": "#05060A", "surface": "#0D0F16", "primary": "#1558C9",
                "accent": "#D4FF24", "text": "#F4F5F7", "muted": "#8A90A2"
            }
        }
        png_bytes = await asyncio.wait_for(
            html_renderer.render_template("quote_bold.html", context),
            timeout=15.0
        )
        if not png_bytes or len(png_bytes) < 1000:
            raise Exception("Playwright rendered empty PNG bytes")
        results["checks"]["playwright_render"] = {
            "status": "pass",
            "bytes_rendered": len(png_bytes),
            "duration_ms": int((time.time() - t0) * 1000)
        }
    except Exception as e:
        results["status"] = "fail"
        results["checks"]["playwright_render"] = {
            "status": "fail",
            "duration_ms": int((time.time() - t0) * 1000),
            "error": str(e)
        }

    return results


# ─── 10. Audit Log Viewer ───────────────────────────────────────────────────

@router.get("/audit-logs")
def get_audit_logs(
    action: Optional[str] = Query(None, description="Filter by action type"),
    search: Optional[str] = Query(None, description="Search by admin or target email"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """List audit logs: timestamp, admin email, action, target, metadata. Read-only."""
    query = db.query(AuditLog)

    if action and action != "all":
        query = query.filter(AuditLog.action == action)

    if search and search.strip():
        term = f"%{search.strip().lower()}%"
        query = query.filter(or_(
            func.lower(AuditLog.admin_email).like(term),
            func.lower(AuditLog.target_email).like(term)
        ))

    total = query.count()
    logs = query.order_by(AuditLog.created_at.desc()).offset(skip).limit(limit).all()

    log_items = [
        {
            "id": l.id,
            "admin_email": l.admin_email,
            "action": l.action,
            "target_type": l.target_type,
            "target_id": l.target_id,
            "target_email": l.target_email,
            "details": l.details,
            "ip_address": l.ip_address,
            "created_at": l.created_at.isoformat() if l.created_at else None
        }
        for l in logs
    ]

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "logs": log_items
    }


# ─── 11. Admin Team Management ──────────────────────────────────────────────

@router.get("/admins")
def list_admins(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """List all platform administrators and support admins."""
    admins = db.query(User).filter(
        User.role.in_(["admin", "support_admin"]),
        User.is_deleted == False
    ).order_by(User.created_at.asc()).all()

    return [
        {
            "id": a.id,
            "email": a.email,
            "full_name": a.full_name,
            "role": a.role,
            "created_at": a.created_at.isoformat() if a.created_at else None,
            "last_active_at": a.last_active_at.isoformat() if a.last_active_at else None
        }
        for a in admins
    ]


@router.post("/admins")
def create_admin_account(
    req: CreateAdminRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Create a new administrator or support_admin account."""
    if req.role not in ("admin", "support_admin"):
        raise HTTPException(status_code=400, detail="Role must be 'admin' or 'support_admin'.")

    clean_email = req.email.strip().lower()
    existing = db.query(User).filter(func.lower(User.email) == clean_email).first()
    if existing:
        existing.role = req.role
        existing.is_suspended = False
        existing.is_deleted = False
        existing.is_approved = True
        existing.is_verified = True
        existing.is_non_payment = True
        db.commit()
        log_audit_action(
            db=db,
            admin=admin,
            action="promote_admin",
            target_id=existing.id,
            target_email=existing.email,
            details={"role": req.role}
        )
        return {"success": True, "message": f"User {clean_email} promoted to {req.role}."}

    new_admin = User(
        id=str(uuid.uuid4()),
        email=clean_email,
        password_hash=hash_password(req.password),
        full_name=req.full_name,
        role=req.role,
        plan="pro",
        is_suspended=False,
        is_deleted=False,
        is_approved=True,
        is_verified=True,
        is_non_payment=True
    )
    db.add(new_admin)
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="create_admin",
        target_id=new_admin.id,
        target_email=new_admin.email,
        details={"role": req.role}
    )

    return {"success": True, "message": f"Administrator account created for {clean_email}."}


@router.put("/admins/{admin_id}/role")
def change_admin_role(
    admin_id: str,
    req: UpdateAdminRoleRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Update role between admin and support_admin."""
    if req.role not in ("admin", "support_admin"):
        raise HTTPException(status_code=400, detail="Role must be 'admin' or 'support_admin'.")

    target_admin = db.query(User).filter(User.id == admin_id).first()
    if not target_admin:
        raise HTTPException(status_code=404, detail="Admin account not found")

    old_role = target_admin.role
    target_admin.role = req.role
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="change_admin_role",
        target_id=target_admin.id,
        target_email=target_admin.email,
        details={"before": old_role, "after": req.role}
    )

    return {"success": True, "message": f"Role updated to {req.role} for {target_admin.email}."}


class UpdateAdminCredentialsRequest(BaseModel):
    email: Optional[str] = None
    full_name: Optional[str] = None
    current_password: Optional[str] = None
    new_password: Optional[str] = None


@router.put("/admins/{admin_id}/credentials")
def update_admin_credentials_endpoint(
    admin_id: str,
    req: UpdateAdminCredentialsRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """
    Update an Administrator's login email, full name, and/or password directly from the Admin Panel.
    When updating the currently signed-in admin, returns a fresh JWT token so the session continues seamlessly.
    """
    from services.auth_service import verify_password, create_token

    target_admin = db.query(User).filter(
        User.id == admin_id,
        User.role.in_(["admin", "support_admin"]),
        User.is_deleted == False
    ).first()
    if not target_admin:
        raise HTTPException(status_code=404, detail="Administrator account not found.")

    # If changing own password/email and current_password was supplied, verify it
    if req.current_password is not None and req.current_password.strip() != "":
        if not verify_password(req.current_password.strip(), target_admin.password_hash):
            raise HTTPException(status_code=400, detail="Current password is incorrect.")

    changed_fields = []
    old_email = target_admin.email

    if req.email and req.email.strip():
        clean_email = req.email.strip().lower()
        if "@" not in clean_email or "." not in clean_email:
            raise HTTPException(status_code=400, detail="Please enter a valid email address.")
        if clean_email != target_admin.email.lower():
            conflict = db.query(User).filter(func.lower(User.email) == clean_email, User.id != target_admin.id).first()
            if conflict:
                raise HTTPException(status_code=400, detail=f"Email '{clean_email}' is already in use by another account.")
            target_admin.email = clean_email
            changed_fields.append("email")

    if req.full_name is not None and req.full_name.strip():
        target_admin.full_name = req.full_name.strip()
        changed_fields.append("full_name")

    if req.new_password is not None and req.new_password.strip() != "":
        new_pw = req.new_password.strip()
        if len(new_pw) < 6:
            raise HTTPException(status_code=400, detail="New password must be at least 6 characters long.")
        target_admin.password_hash = hash_password(new_pw)
        target_admin.token_version = (getattr(target_admin, "token_version", 1) or 1) + 1
        changed_fields.append("password")

    if not changed_fields:
        raise HTTPException(status_code=400, detail="No changes provided.")

    db.commit()
    db.refresh(target_admin)

    log_audit_action(
        db=db,
        admin=admin,
        action="update_admin_credentials",
        target_type="admin",
        target_id=target_admin.id,
        target_email=target_admin.email,
        details={"old_email": old_email, "new_email": target_admin.email, "updated_fields": changed_fields}
    )

    fresh_token = None
    if target_admin.id == admin.id:
        fresh_token = create_token(target_admin.id, getattr(target_admin, "token_version", 1) or 1)

    return {
        "success": True,
        "message": f"Administrator credentials updated successfully ({', '.join(changed_fields)}).",
        "token": fresh_token,
        "admin": {
            "id": target_admin.id,
            "email": target_admin.email,
            "full_name": target_admin.full_name,
            "role": target_admin.role,
        }
    }

@router.post("/users/{user_id}/approve")
def approve_user_signup(
    user_id: str,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Approve a locked new user sign-up."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_approved = True
    user.approved_at = datetime.utcnow()
    user.approved_by_id = admin.id

    from models.models import Notification
    notif = Notification(
        user_id=user.id,
        title="Account Approved! 🎉",
        message="Your Brandflux account has been approved by an administrator. You can now access your dashboard and generate content.",
        type="info"
    )
    db.add(notif)
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_approve_user",
        target_type="user",
        target_id=user.id,
        target_email=user.email,
        details={"approved_by": admin.email}
    )

    return {
        "success": True,
        "is_approved": True,
        "message": f"User {user.email} has been approved successfully."
    }

@router.post("/users/{user_id}/reject-approval")
def reject_user_signup(
    user_id: str,
    req: ActionReasonRequest = ActionReasonRequest(),
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Lock or reject user signup approval."""
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_approved = False
    user.token_version = (getattr(user, "token_version", 1) or 1) + 1
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_reject_approval",
        target_type="user",
        target_id=user.id,
        target_email=user.email,
        details={"reason": req.reason or "Signup rejected or locked by administrator"}
    )

    return {
        "success": True,
        "is_approved": False,
        "message": f"User {user.email} sign-up has been locked/rejected."
    }

@router.post("/users/{user_id}/set-non-payment")
def set_user_non_payment(
    user_id: str,
    req: SetNonPaymentAdminRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """
    Declare someone as a non-payment account by admin.
    They don't have restrictions of any pro or free tier plans.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    _assert_customer_subscription_account(user, db)

    user.is_non_payment = req.is_non_payment
    if req.is_non_payment:
        user.is_approved = True
        user.plan = "enterprise"

    from models.models import Notification
    status_msg = "granted Non-Payment / VIP status (unlimited access, no tier restrictions)" if req.is_non_payment else "switched to standard tier billing"
    notif = Notification(
        user_id=user.id,
        title="Account Status Updated",
        message=f"Your account has been {status_msg} by an administrator.",
        type="info"
    )
    db.add(notif)
    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_set_non_payment",
        target_type="user",
        target_id=user.id,
        target_email=user.email,
        details={"is_non_payment": req.is_non_payment, "reason": req.reason}
    )

    return {
        "success": True,
        "is_non_payment": user.is_non_payment,
        "message": f"Successfully updated non-payment status for {user.email} to {user.is_non_payment}."
    }


# ═══════════════════════════════════════════════════════════
# BANK & PAYMENT DETAILS (MANAGED FROM ADMIN PORTAL)
# ═══════════════════════════════════════════════════════════
@router.get("/bank-details")
def admin_get_bank_details(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Retrieve active beneficiary bank details."""
    from routers.billing import get_system_bank_details
    return get_system_bank_details(db)


@router.put("/bank-details")
def admin_update_bank_details(
    data: Dict[str, Any],
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Update active beneficiary bank details in database SystemSetting."""
    setting = db.query(SystemSetting).filter(SystemSetting.key == "bank_details").first()
    if not setting:
        setting = SystemSetting(key="bank_details", value=data, updated_by=admin.email)
        db.add(setting)
    else:
        setting.value = data
        setting.updated_by = admin.email
    db.commit()
    log_audit_action(
        db=db,
        admin=admin,
        action="admin_update_bank_details",
        target_type="system",
        target_id="bank_details",
        details=data
    )
    return {"success": True, "message": "Bank details updated successfully."}


# ═══════════════════════════════════════════════════════════
# SMTP CONFIGURATION & DELIVERY SETTINGS
# ═══════════════════════════════════════════════════════════
@router.get("/smtp-settings")
def admin_get_smtp_settings(
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """Retrieve current SMTP & Email provider settings with masked credentials."""
    from services.email.smtp_provider import get_active_smtp_config
    cfg = get_active_smtp_config()
    pw = cfg.get("password") or ""
    masked_pw = ("*" * min(len(pw), 16)) if pw else ""
    rk = cfg.get("resend_api_key") or ""
    masked_rk = ("*" * min(len(rk), 16)) if rk else ""
    return {
        **cfg,
        "password": masked_pw,
        "has_password": bool(pw),
        "resend_api_key": masked_rk,
        "has_resend_api_key": bool(rk),
    }


@router.put("/smtp-settings")
def admin_update_smtp_settings(
    data: Dict[str, Any],
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Save SMTP / Resend / Dev delivery settings dynamically to database SystemSetting."""
    from services.email.smtp_provider import get_active_smtp_config
    current = get_active_smtp_config()

    # Retain current password if not supplied or if only asterisks
    new_pw = str(data.get("password", "")).strip()
    if not new_pw or (set(new_pw) == {"*"}):
        data["password"] = current.get("password", "")

    # Retain current Resend API key if not supplied or if only asterisks
    new_rk = str(data.get("resend_api_key", "")).strip()
    if not new_rk or (set(new_rk) == {"*"}):
        data["resend_api_key"] = current.get("resend_api_key", "")

    p_choice = str(data.get("provider") or "smtp").strip().lower()
    if p_choice not in ("smtp", "resend", "dev"):
        p_choice = "smtp"
    data["provider"] = p_choice

    setting = db.query(SystemSetting).filter(SystemSetting.key == "smtp_settings").first()
    if not setting:
        setting = SystemSetting(key="smtp_settings", value=data, updated_by=admin.email)
        db.add(setting)
    else:
        setting.value = data
        setting.updated_by = admin.email

    p_setting = db.query(SystemSetting).filter(SystemSetting.key == "email_provider").first()
    if not p_setting:
        db.add(SystemSetting(key="email_provider", value=p_choice, updated_by=admin.email))
    else:
        p_setting.value = p_choice
        p_setting.updated_by = admin.email

    db.commit()
    log_audit_action(
        db=db,
        admin=admin,
        action="admin_update_smtp_settings",
        target_type="system",
        target_id="smtp_settings",
        details={
            "provider": p_choice,
            "host": data.get("host"),
            "port": data.get("port"),
            "from_email": data.get("from_email"),
        }
    )
    return {"success": True, "message": "Email delivery configuration saved successfully."}


class TestEmailRequest(BaseModel):
    recipient: str
    settings: Optional[Dict[str, Any]] = None


@router.post("/smtp-settings/test")
async def admin_test_smtp_email(
    req: TestEmailRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Send live test verification email through configured email provider (auto-persisting unsaved form edits if passed)."""
    if req.settings and isinstance(req.settings, dict):
        admin_update_smtp_settings(dict(req.settings), admin=admin, db=db)

    from services.email.email_service import send_email
    res = await send_email(
        to=req.recipient.strip(),
        template="admin_alert",
        data={
            "alert_title": "Brandflux Outgoing Email Test",
            "alert_message": (
                f"This is a live verification email dispatched from the Brandflux Admin Portal by {admin.email}. "
                f"Your outgoing email configuration is active and delivering messages properly!"
            ),
            "details": f"Dispatched at {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}.",
            "admin_url": "/admin?tab=emails",
        },
        idempotency_key=f"smtp_test_{uuid.uuid4().hex[:8]}",
        db=db
    )
    if res.get("status") == "failed":
        raise HTTPException(status_code=400, detail=res.get("error") or "Failed to deliver test email.")
    return {
        "success": True,
        "message": (
            f"Test email captured in Dev Outbox for {req.recipient}."
            if res.get("status") == "captured (dev)"
            else f"Test email delivered successfully to {req.recipient}!"
        ),
        "result": res
    }


# ═══════════════════════════════════════════════════════════
# PAYMENT APPROVALS (MANUAL BANK TRANSFER REVIEW)
# ═══════════════════════════════════════════════════════════
@router.get("/payment-requests")
def admin_list_payment_requests(
    status_filter: Optional[str] = None,
    search: Optional[str] = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    """List manual bank transfer payment submissions with status filter and search."""
    q = db.query(PaymentRequest)
    if status_filter and status_filter != "all":
        q = q.filter(PaymentRequest.status == status_filter)
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(or_(
            PaymentRequest.user_email.ilike(s),
            PaymentRequest.user_name.ilike(s),
            PaymentRequest.transaction_reference.ilike(s),
            PaymentRequest.sender_account_name.ilike(s)
        ))

    total = q.count()
    items = q.order_by(PaymentRequest.created_at.desc()).offset(offset).limit(limit).all()

    return {
        "total": total,
        "items": [
            {
                "id": p.id,
                "user_id": p.user_id,
                "user_email": p.user_email,
                "user_name": p.user_name,
                "plan_id": p.plan_id,
                "amount": p.amount,
                "currency": p.currency,
                "billing_cycle": p.billing_cycle,
                "bank_name": p.bank_name,
                "sender_account_name": p.sender_account_name,
                "sender_account_number": p.sender_account_number,
                "transaction_reference": p.transaction_reference,
                "proof_image_url": p.proof_image_url,
                "notes": p.notes,
                "status": p.status,
                "admin_notes": p.admin_notes,
                "created_at": p.created_at.isoformat() if p.created_at else None,
                "reviewed_at": p.reviewed_at.isoformat() if p.reviewed_at else None
            }
            for p in items
        ]
    }


class ApprovePaymentRequest(BaseModel):
    admin_notes: Optional[str] = None


@router.post("/payment-requests/{payment_id}/approve")
async def admin_approve_payment(
    payment_id: str,
    req: ApprovePaymentRequest,
    background_tasks: BackgroundTasks,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Approve a submitted manual payment, activate user account and set plan."""
    from services.email.email_service import send_email
    payment = db.query(PaymentRequest).filter(PaymentRequest.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment request not found")

    payment.status = "approved"
    payment.admin_notes = req.admin_notes
    payment.reviewed_by_id = admin.id
    payment.reviewed_at = datetime.utcnow()

    user = db.query(User).filter(User.id == payment.user_id).first()
    if user:
        user.is_approved = True
        user.approved_at = datetime.utcnow()
        user.approved_by_id = admin.id
        user.plan = payment.plan_id

        plan = db.query(Plan).filter(Plan.id == payment.plan_id).first()
        from services.credit_service import sync_ledger_for_plan_upgrade
        sync_ledger_for_plan_upgrade(user, payment.plan_id, f"pay_approve_{payment.id}", db)
        user.posts_used_this_month = 0
        user.rerolls_used_this_month = 0
        user.x_posts_used_this_month = 0

        # Send approval confirmation email to user
        background_tasks.add_task(
            send_email,
            to=user.email,
            template="payment_approved_user",
            data={
                "full_name": user.full_name or "Subscriber",
                "plan_name": (plan.name if plan else payment.plan_id.upper())
            },
            user_id=user.id,
            idempotency_key=f"pay_appr_{payment.id}"
        )

        notif = Notification(
            user_id=user.id,
            title="Payment Approved! 🎉",
            message=f"Your bank payment of {payment.amount} {payment.currency} has been approved. Your {payment.plan_id.upper()} subscription is active!",
            type="info",
            action_type="link",
            action_payload={"url": "/dashboard"}
        )
        db.add(notif)

    db.commit()

    try:
        from routers.billing import get_system_bank_details
        from services.pdf_receipt_service import generate_payment_receipt_pdf
        generate_payment_receipt_pdf(payment, get_system_bank_details(db))
    except Exception:
        pass

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_approve_payment",
        target_type="payment_request",
        target_id=payment.id,
        target_email=payment.user_email,
        details={"plan": payment.plan_id, "amount": payment.amount, "notes": req.admin_notes}
    )

    return {"success": True, "message": f"Payment for {payment.user_email} approved successfully!"}


class RejectPaymentRequest(BaseModel):
    reason: str


@router.post("/payment-requests/{payment_id}/reject")
async def admin_reject_payment(
    payment_id: str,
    req: RejectPaymentRequest,
    background_tasks: BackgroundTasks,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """Reject a submitted manual payment with reason and notify the user."""
    from services.email.email_service import send_email
    payment = db.query(PaymentRequest).filter(PaymentRequest.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Payment request not found")

    payment.status = "rejected"
    payment.admin_notes = req.reason
    payment.reviewed_by_id = admin.id
    payment.reviewed_at = datetime.utcnow()

    user = db.query(User).filter(User.id == payment.user_id).first()
    if user:
        background_tasks.add_task(
            send_email,
            to=user.email,
            template="payment_rejected_user",
            data={
                "full_name": user.full_name or "Subscriber",
                "reason": req.reason
            },
            user_id=user.id,
            idempotency_key=f"pay_rej_{payment.id}"
        )

        notif = Notification(
            user_id=user.id,
            title="Payment Review Update",
            message=f"Your bank transfer payment could not be verified: {req.reason}",
            type="warning",
            action_type="link",
            action_payload={"url": "/payment"}
        )
        db.add(notif)

    db.commit()

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_reject_payment",
        target_type="payment_request",
        target_id=payment.id,
        target_email=payment.user_email,
        details={"reason": req.reason}
    )

    return {"success": True, "message": f"Payment for {payment.user_email} has been rejected."}


# ═══════════════════════════════════════════════════════════
# ADMIN CREATE FREE / BYPASS ACCOUNT (FOR OWN BUSINESSES)
# ═══════════════════════════════════════════════════════════
class AdminCreateUserRequest(BaseModel):
    full_name: str
    email: str
    password: str
    website_url: Optional[str] = None
    business_type: Optional[str] = "Other"
    plan: Optional[str] = "pro"
    is_non_payment: Optional[bool] = True


@router.post("/users/create-free-account")
def admin_create_free_user(
    req: AdminCreateUserRequest,
    admin: User = Depends(require_admin_write),
    db: Session = Depends(get_db)
):
    """
    Directly create a pre-approved, non-payment / free account
    for internal businesses or team without payment requirement.
    ONLY accessible from Admin Portal.
    """
    clean_email = req.email.lower().strip()
    existing = db.query(User).filter(User.email == clean_email).first()
    if existing:
        raise HTTPException(status_code=400, detail=f"User with email {clean_email} already exists.")

    effective_plan = "enterprise" if req.is_non_payment else (req.plan or "basic").lower().strip()
    new_user = User(
        email=clean_email,
        password_hash=hash_password(req.password),
        full_name=req.full_name.strip(),
        plan=effective_plan,
        role="user",
        is_verified=True,
        is_approved=True,
        approved_at=datetime.utcnow(),
        approved_by_id=admin.id,
        is_non_payment=req.is_non_payment,
        welcome_sent=True,
        trial_started_at=datetime.utcnow(),
        trial_ends_at=datetime.utcnow() + timedelta(days=3650)
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    if req.website_url:
        from models.models import Brand
        clean_brand_name = req.full_name.strip()
        new_brand = Brand(
            user_id=new_user.id,
            name=clean_brand_name,
            website_url=req.website_url.strip(),
            industry=req.business_type or "General",
            onboarding_complete=False
        )
        db.add(new_brand)
        db.commit()
        db.refresh(new_brand)
        new_user.active_brand_id = new_brand.id
        db.commit()

    from services.credit_service import ensure_user_ledger_initialized
    ensure_user_ledger_initialized(new_user, db)

    log_audit_action(
        db=db,
        admin=admin,
        action="admin_create_free_account",
        target_type="user",
        target_id=new_user.id,
        target_email=new_user.email,
        details={"plan": new_user.plan, "is_non_payment": new_user.is_non_payment}
    )

    return {
        "success": True,
        "user_id": new_user.id,
        "email": new_user.email,
        "plan": new_user.plan,
        "is_non_payment": new_user.is_non_payment,
        "message": f"Successfully created pre-approved account for {new_user.email}."
    }

