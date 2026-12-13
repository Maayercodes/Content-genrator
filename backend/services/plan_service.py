import os
import logging
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session
from fastapi import HTTPException, status

from models.models import User, Brand, Plan, SocialAccount, DailySession, SystemSetting
from services.credit_service import (
    get_user_credit_balance,
    deduct_post_credit,
    normalize_plan_key,
    normalize_image_resolution,
    get_resolution_credit_cost,
)

logger = logging.getLogger(__name__)

ALL_SUPPORTED_PLATFORMS = ["facebook", "instagram", "linkedin", "twitter", "tiktok"]
BASIC_PLATFORMS = ["facebook", "instagram", "linkedin"]
ALL_RESOLUTIONS = ["1K", "2K", "4K"]

DEFAULT_PLANS: Dict[str, Dict[str, Any]] = {
    "trial": {
        "id": "trial",
        "name": "Free Trial",
        "description": "14-day introductory trial to test BrandFlux studio.",
        "price_usd": 0,
        "price_annual_usd": 0,
        "price_local": None,
        "is_custom_pricing": False,
        "contact_url": None,
        "credits": 15,
        "brands": 1,
        "platforms": 3,
        "allowed_platforms": list(BASIC_PLATFORMS),
        "supported_resolutions": list(ALL_RESOLUTIONS),
        "max_posts_per_day": 5,
        "daily_generation_cap": 10,
        "reroll_pool": 3,
        "x_allowed": False,
        "x_monthly_allowance": 0,
        "max_approvers": 1,
        "sort_order": 0,
        "is_active": False,
        "features": [
            "15 Trial Credits (1K = 1 credit)",
            "1 Registered Company",
            "Facebook, Instagram & LinkedIn",
            "1K, 2K & 4K Image Generation"
        ]
    },
    "basic": {
        "id": "basic",
        "name": "Basic",
        "description": "Essential AI visual creation and publishing for growing single-company brands.",
        "price_usd": 20,
        "price_annual_usd": 192,
        "price_local": None,
        "is_custom_pricing": False,
        "contact_url": None,
        "credits": 300,
        "brands": 1,
        "platforms": 3,
        "allowed_platforms": list(BASIC_PLATFORMS),
        "supported_resolutions": list(ALL_RESOLUTIONS),
        "max_posts_per_day": 10,
        "daily_generation_cap": 50,
        "reroll_pool": 15,
        "x_allowed": False,
        "x_monthly_allowance": 0,
        "max_approvers": 1,
        "sort_order": 1,
        "is_active": True,
        "features": [
            "300 Monthly Credits (1K = 1, 2K = 2, 4K = 4 credits)",
            "Supports 1K, 2K & 4K Image Generation",
            "Facebook, Instagram & LinkedIn Publishing",
            "1 Active Registered Company (Flexible Replacement)",
            "Brand Kit Extraction & Auto Logo Compositing",
            "1-Click Post Now & Calendar Scheduler",
            "1 Team Approver Seat"
        ]
    },
    "pro": {
        "id": "pro",
        "name": "Pro",
        "description": "Full multi-channel social automation including X (Twitter) and TikTok.",
        "price_usd": 40,
        "price_annual_usd": 384,
        "price_local": None,
        "is_custom_pricing": False,
        "contact_url": None,
        "credits": 700,
        "brands": 1,
        "platforms": 5,
        "allowed_platforms": list(ALL_SUPPORTED_PLATFORMS),
        "supported_resolutions": list(ALL_RESOLUTIONS),
        "max_posts_per_day": 25,
        "daily_generation_cap": 100,
        "reroll_pool": 40,
        "x_allowed": True,
        "x_monthly_allowance": 200,
        "max_approvers": 3,
        "sort_order": 2,
        "is_active": True,
        "features": [
            "700 Monthly Credits (1K = 1, 2K = 2, 4K = 4 credits)",
            "Supports 1K, 2K & 4K Image Generation",
            "All Platforms: Facebook, Instagram, LinkedIn, X & TikTok",
            "1 Active Registered Company (Flexible Replacement)",
            "Multi-Slide Carousels & Autopilot Weekly Planner",
            "Performance Analytics & AI Strategy Guidance",
            "3 Team Approver Seats"
        ]
    },
    "premium": {
        "id": "premium",
        "name": "Premium",
        "description": "High-volume 4K studio power and full omnichannel publishing for scaling brands.",
        "price_usd": 90,
        "price_annual_usd": 864,
        "price_local": None,
        "is_custom_pricing": False,
        "contact_url": None,
        "credits": 1500,
        "brands": 1,
        "platforms": 5,
        "allowed_platforms": list(ALL_SUPPORTED_PLATFORMS),
        "supported_resolutions": list(ALL_RESOLUTIONS),
        "max_posts_per_day": 999,
        "daily_generation_cap": 300,
        "reroll_pool": 100,
        "x_allowed": True,
        "x_monthly_allowance": 500,
        "max_approvers": 10,
        "sort_order": 3,
        "is_active": True,
        "features": [
            "1,500 Monthly Credits (1K = 1, 2K = 2, 4K = 4 credits)",
            "Supports 1K, 2K & 4K Ultra-HD Image Generation",
            "All Platforms: Facebook, Instagram, LinkedIn, X & TikTok",
            "1 Active Registered Company (Flexible Replacement)",
            "Unlimited Daily Publishing & Priority Queue",
            "Advanced Analytics & Autonomous Autopilot",
            "10 Team Approver Seats"
        ]
    },
    "enterprise": {
        "id": "enterprise",
        "name": "Enterprise",
        "description": "Custom-tailored credits, multi-company workspaces, and dedicated SLAs for organizations.",
        "price_usd": 0,
        "price_annual_usd": 0,
        "price_local": "Negotiable",
        "is_custom_pricing": True,
        "contact_url": "mailto:info@tntinnov.com?subject=BrandFlux%20Enterprise%20Plan%20Inquiry",
        "credits": 3000,
        "brands": 5,
        "platforms": 5,
        "allowed_platforms": list(ALL_SUPPORTED_PLATFORMS),
        "supported_resolutions": list(ALL_RESOLUTIONS),
        "max_posts_per_day": 999,
        "daily_generation_cap": 1000,
        "reroll_pool": 250,
        "x_allowed": True,
        "x_monthly_allowance": 9999,
        "max_approvers": 25,
        "sort_order": 4,
        "is_active": True,
        "features": [
            "Custom Monthly Credit Allocation",
            "Supports 1K, 2K & 4K Ultra-HD Image Generation",
            "Configurable Social Media Platforms (All Channels)",
            "Configurable Multi-Company Workspace Limits",
            "Custom Team Approver Seats & Role Controls",
            "Dedicated Onboarding & Priority Engineering Support"
        ]
    }
}

CORE_PUBLIC_PLAN_IDS = ("basic", "pro", "premium", "enterprise")


def canonicalize_platform(platform: str) -> str:
    """Normalize platform identifiers to ('facebook', 'instagram', 'linkedin', 'twitter', 'tiktok')."""
    p = (platform or "").lower().strip()
    if p in ("fb", "facebook", "facebook_post"):
        return "facebook"
    if p in ("ig", "instagram", "instagram_post", "instagram_story"):
        return "instagram"
    if p in ("li", "linkedin", "linkedin_post"):
        return "linkedin"
    if p in ("x", "twitter", "twitter_post"):
        return "twitter"
    if p in ("tt", "tiktok", "tiktok_video"):
        return "tiktok"
    if p == "meta":
        return "facebook"
    return p


def normalize_platform_list(platforms: Optional[List[str]]) -> List[str]:
    if not platforms or not isinstance(platforms, list):
        return []
    seen = []
    for raw in platforms:
        canon = canonicalize_platform(str(raw))
        if canon in ALL_SUPPORTED_PLATFORMS and canon not in seen:
            seen.append(canon)
    return seen


def ensure_four_tier_plans_seeded(db: Session) -> None:
    """
    One-time migration to initialize the finalized 4-tier BrandFlux pricing structure
    (Basic $20/300cr, Pro $40/700cr, Premium $90/1500cr, Enterprise Negotiable)
    without overwriting any subsequent Administrator edits in the database.
    """
    migration_flag = db.query(SystemSetting).filter(SystemSetting.key == "pricing_v2_4tier_migrated").first()
    already_migrated = bool(migration_flag and migration_flag.value is True)

    if not already_migrated:
        for plan_id, spec in DEFAULT_PLANS.items():
            p = db.query(Plan).filter(Plan.id == plan_id).first()
            if not p:
                p = Plan(id=plan_id, name=spec["name"])
                db.add(p)
            p.name = spec["name"]
            p.description = spec["description"]
            p.price_usd = spec["price_usd"]
            p.price_annual_usd = spec["price_annual_usd"]
            p.price_local = spec["price_local"]
            p.is_custom_pricing = spec["is_custom_pricing"]
            p.contact_url = spec["contact_url"]
            p.credits = spec["credits"]
            p.brands = spec["brands"]
            p.platforms = spec["platforms"]
            p.allowed_platforms = list(spec["allowed_platforms"])
            p.supported_resolutions = list(spec["supported_resolutions"])
            p.max_posts_per_day = spec["max_posts_per_day"]
            p.daily_generation_cap = spec["daily_generation_cap"]
            p.reroll_pool = spec["reroll_pool"]
            p.x_allowed = spec["x_allowed"]
            p.x_monthly_allowance = spec["x_monthly_allowance"]
            p.max_approvers = spec["max_approvers"]
            p.sort_order = spec["sort_order"]
            p.features = list(spec["features"])
            p.is_active = spec["is_active"]

        # Deactivate legacy starter/growth rows from public listing and migrate legacy user plan keys
        for legacy_id in ("starter", "growth"):
            leg = db.query(Plan).filter(Plan.id == legacy_id).first()
            if leg:
                leg.is_active = False

        db.query(User).filter(User.plan == "starter").update({"plan": "basic"}, synchronize_session=False)
        db.query(User).filter(User.plan == "growth").update({"plan": "pro"}, synchronize_session=False)

        if not migration_flag:
            db.add(SystemSetting(key="pricing_v2_4tier_migrated", value=True, updated_by="system_migration"))
        else:
            migration_flag.value = True
        db.commit()
        logger.info("✅ Seeded BrandFlux 4-tier pricing plans (Basic, Pro, Premium, Enterprise).")
        return

    # Already migrated: only seed missing core rows without touching admin-configured values
    changed = False
    for plan_id in ("trial", "basic", "pro", "premium", "enterprise"):
        existing = db.query(Plan).filter(Plan.id == plan_id).first()
        if not existing:
            spec = DEFAULT_PLANS[plan_id]
            db.add(Plan(
                id=plan_id,
                name=spec["name"],
                description=spec["description"],
                price_usd=spec["price_usd"],
                price_annual_usd=spec["price_annual_usd"],
                price_local=spec["price_local"],
                is_custom_pricing=spec["is_custom_pricing"],
                contact_url=spec["contact_url"],
                credits=spec["credits"],
                brands=spec["brands"],
                platforms=spec["platforms"],
                allowed_platforms=list(spec["allowed_platforms"]),
                supported_resolutions=list(spec["supported_resolutions"]),
                max_posts_per_day=spec["max_posts_per_day"],
                daily_generation_cap=spec["daily_generation_cap"],
                reroll_pool=spec["reroll_pool"],
                x_allowed=spec["x_allowed"],
                x_monthly_allowance=spec["x_monthly_allowance"],
                max_approvers=spec["max_approvers"],
                sort_order=spec["sort_order"],
                features=list(spec["features"]),
                is_active=spec["is_active"]
            ))
            changed = True
    if changed:
        db.commit()


def get_plan(db: Session, plan_id: str) -> Plan:
    """Retrieve plan by id from database (respecting Admin edits), seeding defaults only if missing."""
    ensure_four_tier_plans_seeded(db)
    clean_id = normalize_plan_key(plan_id)

    plan = db.query(Plan).filter(Plan.id == clean_id).first()
    if not plan and plan_id:
        plan = db.query(Plan).filter(Plan.id == plan_id.lower().strip()).first()
    if not plan:
        defaults = DEFAULT_PLANS.get(clean_id, DEFAULT_PLANS["basic"])
        plan = Plan(
            id=clean_id if clean_id in DEFAULT_PLANS else "basic",
            name=defaults["name"],
            description=defaults.get("description"),
            price_usd=defaults["price_usd"],
            price_annual_usd=defaults["price_annual_usd"],
            price_local=defaults.get("price_local"),
            is_custom_pricing=defaults.get("is_custom_pricing", False),
            contact_url=defaults.get("contact_url"),
            credits=defaults["credits"],
            brands=defaults["brands"],
            platforms=defaults["platforms"],
            allowed_platforms=list(defaults["allowed_platforms"]),
            supported_resolutions=list(defaults["supported_resolutions"]),
            max_posts_per_day=defaults["max_posts_per_day"],
            daily_generation_cap=defaults["daily_generation_cap"],
            reroll_pool=defaults["reroll_pool"],
            x_allowed=defaults["x_allowed"],
            x_monthly_allowance=defaults["x_monthly_allowance"],
            max_approvers=defaults.get("max_approvers", 1),
            sort_order=defaults.get("sort_order", 1),
            features=list(defaults.get("features", [])),
            is_active=defaults.get("is_active", True)
        )
        try:
            db.add(plan)
            db.commit()
            db.refresh(plan)
        except Exception:
            db.rollback()
    return plan


def get_plan_allowed_platforms(plan: Plan) -> List[str]:
    """Return normalized list of allowed platforms for a Plan row."""
    raw = getattr(plan, "allowed_platforms", None)
    if raw and isinstance(raw, list) and len(raw) > 0:
        norm = normalize_platform_list(raw)
        if norm:
            return norm
    if plan.id in ("basic", "trial", "starter"):
        if getattr(plan, "x_allowed", False):
            return ["facebook", "instagram", "linkedin", "twitter"]
        return list(BASIC_PLATFORMS)
    return list(ALL_SUPPORTED_PLATFORMS)


def get_plan_supported_resolutions(plan: Plan) -> List[str]:
    raw = getattr(plan, "supported_resolutions", None)
    if raw and isinstance(raw, list) and len(raw) > 0:
        valid = [str(r).strip().upper() for r in raw if str(r).strip().upper() in ALL_RESOLUTIONS]
        if valid:
            return valid
    return list(ALL_RESOLUTIONS)


def get_allowed_platforms_for_user(db: Session, user: User, plan: Optional[Plan] = None) -> List[str]:
    """Return allowed social platforms for a user, honoring parent Creator subscription for Approvers, VIP status, and Enterprise overrides."""
    if getattr(user, "is_non_payment", False) or getattr(user, "role", "") in ("admin", "support_admin"):
        return list(ALL_SUPPORTED_PLATFORMS)

    from services.brand_service import resolve_parent_creator
    parent = resolve_parent_creator(user, db)
    if parent and parent.id != user.id:
        if getattr(parent, "is_suspended", False) or getattr(parent, "is_deleted", False) or not getattr(parent, "is_approved", True):
            return []
        return get_allowed_platforms_for_user(db, parent)

    custom_plats = getattr(user, "custom_allowed_platforms", None)
    if custom_plats and isinstance(custom_plats, list) and len(custom_plats) > 0:
        norm_custom = normalize_platform_list(custom_plats)
        if norm_custom:
            return norm_custom

    plan_obj = plan or get_plan(db, user.plan)
    return get_plan_allowed_platforms(plan_obj)


def get_user_brands_limit(db: Session, user: User, plan: Optional[Plan] = None) -> int:
    """
    Return maximum active registered companies allowed for the user:
    - Basic, Pro, Premium: 1 active company at a time (or admin-configured plan.brands).
    - Enterprise: custom_brands_limit if configured on user, else plan.brands.
    """
    if getattr(user, "is_non_payment", False) or getattr(user, "role", "") in ("admin", "support_admin"):
        return 999999

    custom_limit = getattr(user, "custom_brands_limit", None)
    if custom_limit is not None and int(custom_limit) > 0:
        return int(custom_limit)

    plan_obj = plan or get_plan(db, user.plan)
    return max(1, int(plan_obj.brands or 1))


def is_platform_allowed_for_user(db: Session, user: User, platform: str) -> bool:
    canon = canonicalize_platform(platform)
    if canon not in ALL_SUPPORTED_PLATFORMS:
        return True
    allowed = get_allowed_platforms_for_user(db, user)
    return canon in allowed


def get_user_plan_limits(db: Session, user: User) -> Dict[str, Any]:
    """Calculate real-time plan status, billing cycle, platform permissions, and quota usage for a user."""
    from services.brand_service import is_approver_only_user, resolve_parent_creator
    if is_approver_only_user(user, db):
        parent = resolve_parent_creator(user, db)
        parent_active = bool(
            parent
            and not getattr(parent, "is_deleted", False)
            and not getattr(parent, "is_suspended", False)
            and getattr(parent, "is_approved", True)
        )
        parent_limits = get_user_plan_limits(db, parent) if (parent and parent.id != user.id and parent_active) else None
        inherited_platforms = parent_limits["allowed_platforms"] if parent_limits else []
        inherited_resolutions = parent_limits["supported_resolutions"] if parent_limits else list(ALL_RESOLUTIONS)
        parent_plan_name = parent_limits["plan_name"] if parent_limits else "Inactive Parent Subscription"

        return {
            "plan_id": "approver",
            "plan_name": f"Approver (Under {parent.email})" if parent else "Approver Account",
            "is_approver": True,
            "parent_user_id": parent.id if parent else None,
            "parent_user_email": parent.email if parent else None,
            "parent_plan_id": parent_limits["plan_id"] if parent_limits else None,
            "parent_plan_name": parent_plan_name,
            "parent_subscription_active": parent_active,
            "price_usd": 0,
            "price_annual_usd": 0,
            "is_custom_pricing": False,
            "credits_remaining": 0,
            "monthly_credits": 0,
            "is_trial": False,
            "trial_days_left": 0,
            "trial_is_expired": not parent_active,
            "trial_ends_at": None,
            "current_period_start": parent_limits.get("current_period_start") if parent_limits else None,
            "current_period_end": parent_limits.get("current_period_end") if parent_limits else None,
            "free_rerolls_left": 0,
            "rerolls_pool": 0,
            "rerolls_used": 0,
            "generations_today": 0,
            "daily_generation_cap": 0,
            "max_posts_per_day": 0,
            "brands_used": 0,
            "brands_limit": 0,
            "platforms_used": 0,
            "platforms_limit": len(inherited_platforms),
            "allowed_platforms": inherited_platforms,
            "supported_resolutions": inherited_resolutions,
            "resolution_costs": {"1K": 1, "2K": 2, "4K": 4},
            "x_allowed": "twitter" in inherited_platforms,
            "tiktok_allowed": "tiktok" in inherited_platforms,
            "x_monthly_allowance": 0,
            "x_posts_used": 0,
            "upgrade_requested_plan": None
        }

    if getattr(user, "is_non_payment", False):
        brands_count = db.query(Brand).filter(Brand.user_id == user.id).count()
        connected_platforms_count = db.query(SocialAccount).filter(
            SocialAccount.user_id == user.id,
            SocialAccount.is_active == True
        ).count()
        return {
            "plan_id": "enterprise",
            "plan_name": "Enterprise",
            "price_usd": 0,
            "price_annual_usd": 0,
            "is_custom_pricing": True,
            "is_non_payment": True,
            "credits_remaining": 999999,
            "monthly_credits": 999999,
            "is_trial": False,
            "trial_days_left": 999,
            "trial_is_expired": False,
            "trial_ends_at": None,
            "current_period_start": None,
            "current_period_end": None,
            "free_rerolls_left": 999999,
            "rerolls_pool": 999999,
            "rerolls_used": 0,
            "generations_today": 0,
            "daily_generation_cap": 999999,
            "max_posts_per_day": 999999,
            "brands_used": brands_count,
            "brands_limit": 999999,
            "platforms_used": connected_platforms_count,
            "platforms_limit": 999999,
            "allowed_platforms": list(ALL_SUPPORTED_PLATFORMS),
            "supported_resolutions": list(ALL_RESOLUTIONS),
            "resolution_costs": {"1K": 1, "2K": 2, "4K": 4},
            "x_allowed": True,
            "tiktok_allowed": True,
            "x_monthly_allowance": 999999,
            "x_posts_used": 0,
            "upgrade_requested_plan": None
        }

    plan_id = normalize_plan_key(user.plan)
    plan = get_plan(db, plan_id)
    credits_info = get_user_credit_balance(user.id, db)
    credits_balance = credits_info.get("balance", 0)
    monthly_quota = credits_info.get("quota", plan.credits)

    now = datetime.utcnow()
    is_trial = plan_id == "trial"
    trial_days_left = 0
    trial_is_expired = False

    if is_trial:
        if user.trial_ends_at:
            delta = user.trial_ends_at - now
            trial_days_left = max(0, delta.days if delta.total_seconds() > 0 else 0)
            if delta.total_seconds() <= 0 or credits_balance <= 0:
                trial_is_expired = True
        else:
            trial_days_left = 14

    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    generations_today = db.query(DailySession).filter(
        DailySession.user_id == user.id,
        DailySession.created_at >= start_of_day
    ).count()

    rerolls_pool = getattr(plan, "reroll_pool", 15)
    rerolls_used = getattr(user, "rerolls_used_this_month", 0) or 0
    free_rerolls_left = max(0, rerolls_pool - rerolls_used)

    brands_count = db.query(Brand).filter(Brand.user_id == user.id).count()
    brands_limit = get_user_brands_limit(db, user, plan=plan)

    connected_platforms_count = db.query(SocialAccount).filter(
        SocialAccount.user_id == user.id,
        SocialAccount.is_active == True
    ).count()

    allowed_platforms = get_allowed_platforms_for_user(db, user, plan=plan)
    supported_resolutions = get_plan_supported_resolutions(plan)
    effective_price = (
        float(user.custom_price_usd)
        if getattr(user, "custom_price_usd", None) is not None
        else plan.price_usd
    )

    return {
        "plan_id": plan.id,
        "plan_name": plan.name,
        "price_usd": effective_price,
        "price_annual_usd": plan.price_annual_usd,
        "is_custom_pricing": bool(getattr(plan, "is_custom_pricing", False)),
        "credits_remaining": credits_balance,
        "monthly_credits": monthly_quota,
        "is_trial": is_trial,
        "trial_days_left": trial_days_left,
        "trial_is_expired": trial_is_expired,
        "trial_ends_at": user.trial_ends_at.isoformat() if user.trial_ends_at else None,
        "current_period_start": user.current_period_start.isoformat() if getattr(user, "current_period_start", None) else None,
        "current_period_end": user.current_period_end.isoformat() if getattr(user, "current_period_end", None) else None,
        "free_rerolls_left": free_rerolls_left,
        "rerolls_pool": rerolls_pool,
        "rerolls_used": rerolls_used,
        "generations_today": generations_today,
        "daily_generation_cap": plan.daily_generation_cap,
        "max_posts_per_day": plan.max_posts_per_day,
        "brands_used": brands_count,
        "brands_limit": brands_limit,
        "platforms_used": connected_platforms_count,
        "platforms_limit": len(allowed_platforms),
        "allowed_platforms": allowed_platforms,
        "supported_resolutions": supported_resolutions,
        "resolution_costs": {"1K": 1, "2K": 2, "4K": 4},
        "x_allowed": "twitter" in allowed_platforms,
        "tiktok_allowed": "tiktok" in allowed_platforms,
        "x_monthly_allowance": plan.x_monthly_allowance,
        "x_posts_used": getattr(user, "x_posts_used_this_month", 0) or 0,
        "upgrade_requested_plan": user.upgrade_requested_plan
    }


def enforce_can_generate_post(
    db: Session,
    user: User,
    required_credits: Optional[float] = None,
    resolution: Optional[str] = "1K"
) -> int:
    """
    Server-side validation before image/post generation:
    1. Validates image resolution ('1K', '2K', '4K') and plan resolution eligibility.
    2. Checks trial expiration & daily generation cap.
    3. Validates user has sufficient credits for the selected resolution (1, 2, or 4 credits).
    Returns the integer credit cost required.
    """
    try:
        norm_res = normalize_image_resolution(resolution)
    except ValueError as ve:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "INVALID_RESOLUTION", "message": str(ve)}
        )

    res_cost = get_resolution_credit_cost(norm_res)
    needed = float(required_credits) if required_credits is not None else float(res_cost)

    if getattr(user, "is_non_payment", False) or getattr(user, "role", "") in ("admin", "support_admin"):
        return res_cost

    limits = get_user_plan_limits(db, user)

    if limits.get("is_approver"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "APPROVER_CANNOT_GENERATE",
                "message": "Approver accounts operate under their parent Creator account purely to review and approve content and do not have independent credit allocations.",
            }
        )

    # 1. Resolution eligibility on plan
    if norm_res not in limits.get("supported_resolutions", ALL_RESOLUTIONS):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "RESOLUTION_NOT_SUPPORTED",
                "message": f"{norm_res} image generation is not enabled on the {limits['plan_name']} plan. Please upgrade your plan.",
                "upgrade_url": "/pricing"
            }
        )

    # 2. Trial Expiry check
    if limits["is_trial"] and limits["trial_is_expired"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TRIAL_EXPIRED",
                "message": "Your 14-day free trial has concluded or credits have been fully used. Upgrade to continue generating and publishing content.",
                "upgrade_url": "/pricing"
            }
        )

    # 3. Daily generation cap check
    if limits["generations_today"] >= limits["daily_generation_cap"]:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail={
                "code": "DAILY_CAP_REACHED",
                "message": f"You have reached your daily generation limit of {limits['daily_generation_cap']} posts for the {limits['plan_name']} plan. Limits reset at midnight UTC.",
                "upgrade_url": "/pricing"
            }
        )

    # 4. Credits balance check against resolution cost
    if limits["credits_remaining"] < needed:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail={
                "code": "INSUFFICIENT_CREDITS",
                "message": (
                    f"Insufficient credits: {norm_res} generation requires {int(needed) if needed.is_integer() else needed} credit(s), "
                    f"but you have {limits['credits_remaining']} credit(s) remaining. Please choose a lower resolution or upgrade your plan."
                ),
                "required_credits": needed,
                "credits_remaining": limits["credits_remaining"],
                "upgrade_url": "/pricing"
            }
        )

    return res_cost


def enforce_can_add_brand(db: Session, user: User) -> None:
    """Server-side check: enforces active registered company limit per subscription plan."""
    if getattr(user, "is_non_payment", False) or getattr(user, "role", "") in ("admin", "support_admin"):
        return
    limits = get_user_plan_limits(db, user)
    if limits["brands_used"] >= limits["brands_limit"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "BRAND_LIMIT_REACHED",
                "message": (
                    f"Your {limits['plan_name']} subscription allows {limits['brands_limit']} active registered company at a time. "
                    f"You can edit or replace your existing company anytime without losing your remaining credits, or contact us for an Enterprise multi-company plan."
                ),
                "brands_used": limits["brands_used"],
                "brands_limit": limits["brands_limit"],
                "upgrade_url": "/pricing"
            }
        )


def enforce_can_use_platform(db: Session, user: User, platform: str, action: str = "publish to") -> None:
    """Server-side check: enforces plan-level platform eligibility (e.g., Basic excludes X and TikTok)."""
    if getattr(user, "is_non_payment", False) or getattr(user, "role", "") in ("admin", "support_admin"):
        return

    limits = get_user_plan_limits(db, user)
    canon = canonicalize_platform(platform)
    allowed = limits.get("allowed_platforms", ALL_SUPPORTED_PLATFORMS)

    if canon in ALL_SUPPORTED_PLATFORMS and canon not in allowed:
        plat_display = "X (Twitter)" if canon == "twitter" else ("TikTok" if canon == "tiktok" else canon.capitalize())
        code = "X_REQUIRES_PRO" if canon == "twitter" else "PLATFORM_NOT_IN_PLAN"
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": code,
                "platform": canon,
                "message": (
                    f"{plat_display} is not available on your {limits['plan_name']} plan. "
                    f"Upgrade to Pro ($40/mo) or Premium ($90/mo) to {action} {plat_display}."
                ),
                "upgrade_url": "/pricing"
            }
        )


def enforce_can_connect_platform(db: Session, user: User, platform: str) -> None:
    """Server-side check: enforces platform eligibility and connected platform count limits."""
    if getattr(user, "is_non_payment", False) or getattr(user, "role", "") in ("admin", "support_admin"):
        return

    enforce_can_use_platform(db, user, platform, action="connect and publish to")

    limits = get_user_plan_limits(db, user)
    canon = canonicalize_platform(platform)

    if limits["platforms_used"] >= limits["platforms_limit"]:
        existing = db.query(SocialAccount).filter(
            SocialAccount.user_id == user.id,
            SocialAccount.platform.in_([canon, platform.lower().strip()]),
            SocialAccount.is_active == True
        ).first()
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PLATFORM_LIMIT_REACHED",
                    "message": f"Your {limits['plan_name']} plan allows up to {limits['platforms_limit']} connected social platform(s). Upgrade your plan to connect more channels.",
                    "upgrade_url": "/pricing"
                }
            )


def consume_reroll_allowance(db: Session, user: User, reference_id: str, resolution: str = "1K") -> Dict[str, Any]:
    if getattr(user, "is_non_payment", False) or getattr(user, "role", "") in ("admin", "support_admin"):
        return {
            "charged_credits": 0,
            "free_rerolls_remaining": 999999,
            "reason": "non_payment_unlimited"
        }

    limits = get_user_plan_limits(db, user)
    pool = limits["rerolls_pool"]
    used = limits["rerolls_used"]
    res_cost = get_resolution_credit_cost(resolution)

    # 1K re-rolls draw from free re-roll pool if available; 2K/4K or exhausted pool deduct resolution credit cost
    if normalize_image_resolution(resolution) == "1K" and used < pool:
        user.rerolls_used_this_month = used + 1
        db.commit()
        return {
            "charged_credits": 0,
            "free_rerolls_remaining": max(0, pool - (used + 1)),
            "reason": "monthly_reroll_pool"
        }
    else:
        charge_amt = 0.5 if normalize_image_resolution(resolution) == "1K" else float(res_cost)
        ok = deduct_post_credit(
            user_id=user.id,
            reference_id=reference_id,
            db=db,
            reason=f"reroll:{normalize_image_resolution(resolution)}",
            amount=charge_amt
        )
        if not ok:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={
                    "code": "INSUFFICIENT_CREDITS",
                    "message": f"Insufficient credits to regenerate at {normalize_image_resolution(resolution)} ({charge_amt} credits required).",
                    "upgrade_url": "/pricing"
                }
            )
        new_balance = get_user_credit_balance(user.id, db)["balance"]
        return {
            "charged_credits": charge_amt,
            "credits_remaining": new_balance,
            "free_rerolls_remaining": max(0, pool - used),
            "reason": "credit_deduction"
        }


def charge_x_publishing_credit(db: Session, user: User, has_link: bool, reference_id: str) -> None:
    if getattr(user, "is_non_payment", False) or getattr(user, "role", "") in ("admin", "support_admin"):
        user.x_posts_used_this_month = (user.x_posts_used_this_month or 0) + 1
        db.commit()
        return

    enforce_can_use_platform(db, user, "twitter", action="publish to")

    if has_link:
        deduct_post_credit(
            user_id=user.id,
            reference_id=reference_id,
            db=db,
            reason="x_link_post_surcharge",
            amount=1.0
        )

    user.x_posts_used_this_month = (user.x_posts_used_this_month or 0) + 1
    db.commit()
