import json
import logging
from typing import Optional, Dict, Any
from sqlalchemy.orm import Session
from fastapi import HTTPException

from sqlalchemy import func
from models.models import User, Brand, BrandMember

logger = logging.getLogger(__name__)

# Plan brand/company limits: Basic, Pro, and Premium allow 1 active company at a time; Enterprise is configurable
PLAN_BRAND_LIMITS = {
    "trial": 1,
    "free": 1,
    "basic": 1,
    "starter": 1,
    "pro": 1,
    "growth": 1,
    "premium": 1,
    "enterprise": 5,
    "agency": 5
}


def get_plan_brand_limit(
    plan: Optional[str],
    db: Optional[Session] = None,
    user: Optional[User] = None
) -> int:
    """Return maximum allowed active companies for a subscription plan or Enterprise override."""
    if db is not None and user is not None:
        from services.plan_service import get_user_brands_limit
        return get_user_brands_limit(db, user)
    if db is not None and plan:
        from services.plan_service import get_plan
        p = get_plan(db, plan)
        if p:
            return max(1, int(p.brands or 1))
    norm_plan = (plan or "basic").lower().strip()
    return PLAN_BRAND_LIMITS.get(norm_plan, 1)


def get_user_brand_role(user: User, brand_id: str, db: Session) -> Optional[str]:
    """
    Determine the user's role for a specific brand ('creator' or 'approver').
    Brand owner (creator) always takes precedence.
    """
    if not user or not brand_id:
        return None

    clean_email = (user.email or "").strip().lower()

    # 1. Direct brand ownership ALWAYS means creator
    brand = db.query(Brand).filter(Brand.id == brand_id).first()
    if brand and brand.user_id == user.id:
        return "creator"

    # 2. Check active/invited brand membership (approver)
    member = db.query(BrandMember).filter(
        BrandMember.brand_id == brand_id,
        (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
        BrandMember.status.in_(["active", "invited"])
    ).first()
    if member:
        return member.role

    return None


def resolve_user_brand(
    user: User,
    db: Session,
    brand_id: Optional[str] = None
) -> Optional[Brand]:
    """
    Resolve the active brand for a user:
    1. If explicit brand_id provided, verify ownership or membership.
    2. If user owns a completed brand, resolve their owned brand (Creator).
    3. If user is an approver for a brand, resolve the creator's brand (Approver).
    4. Fallback to user.active_brand_id or user's first brand.
    """
    if not user:
        return None

    clean_email = (user.email or "").strip().lower()

    # Guard against FastAPI Query object when endpoints are called directly in tests
    if brand_id and not isinstance(brand_id, str):
        brand_id = getattr(brand_id, "default", None)
        if not isinstance(brand_id, str):
            brand_id = None

    # 1. Explicit brand_id provided — must strictly belong to user or active membership
    if brand_id:
        # Check ownership
        brand = db.query(Brand).filter(Brand.id == brand_id, Brand.user_id == user.id).first()
        if brand:
            return brand
        # Check active membership
        membership = db.query(BrandMember).filter(
            BrandMember.brand_id == brand_id,
            (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
            BrandMember.status.in_(["active", "invited"])
        ).first()
        if membership:
            return db.query(Brand).filter(Brand.id == brand_id).first()
        return None

    # 1b. If user has an explicit active_brand_id that is either their owned brand or an active membership, respect it
    if user.active_brand_id:
        active_b = db.query(Brand).filter(Brand.id == user.active_brand_id).first()
        if active_b:
            if active_b.user_id == user.id:
                return active_b
            active_mem = db.query(BrandMember).filter(
                BrandMember.brand_id == active_b.id,
                (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
                BrandMember.status.in_(["active", "invited"])
            ).first()
            if active_mem:
                if active_mem.user_id != user.id or active_mem.status != "active":
                    active_mem.user_id = user.id
                    active_mem.status = "active"
                    db.commit()
                return active_b

    # 2. If user is a dedicated Approver sub-account, ALWAYS resolve the parent Creator's brand first
    #    (prevents any empty placeholder brand from standalone signup from shadowing the parent brand)
    if is_approver_only_user(user, db):
        approver_membership = db.query(BrandMember).filter(
            (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
            BrandMember.role == "approver",
            BrandMember.status.in_(["active", "invited"])
        ).order_by(BrandMember.created_at.desc()).first()
        if approver_membership:
            if approver_membership.user_id != user.id or approver_membership.status != "active":
                approver_membership.user_id = user.id
                approver_membership.status = "active"
            member_brand = db.query(Brand).filter(Brand.id == approver_membership.brand_id).first()
            if member_brand:
                if user.active_brand_id != member_brand.id:
                    user.active_brand_id = member_brand.id
                db.commit()
                return member_brand

    # 2b. If user owns a brand, they are the Creator of that brand
    owned_brand = db.query(Brand).filter(
        Brand.user_id == user.id
    ).order_by(Brand.onboarding_complete.desc(), Brand.created_at.desc()).first()
    if owned_brand:
        return owned_brand

    # 3. Check if user is an Approver for any brand (Approver account)
    approver_membership = db.query(BrandMember).filter(
        (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
        BrandMember.role == "approver",
        BrandMember.status.in_(["active", "invited"])
    ).order_by(BrandMember.created_at.desc()).first()

    if approver_membership:
        if approver_membership.user_id != user.id or approver_membership.status != "active":
            approver_membership.user_id = user.id
            approver_membership.status = "active"

        member_brand = db.query(Brand).filter(Brand.id == approver_membership.brand_id).first()
        if member_brand:
            if user.active_brand_id != member_brand.id:
                user.active_brand_id = member_brand.id
            db.commit()
            return member_brand

    # 4. Fallback to user.active_brand_id (only if owned or active member)
    if user.active_brand_id:
        brand = db.query(Brand).filter(Brand.id == user.active_brand_id).first()
        if brand:
            if brand.user_id == user.id:
                return brand
            active_mem = db.query(BrandMember).filter(
                BrandMember.brand_id == brand.id,
                (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
                BrandMember.status.in_(["active", "invited"])
            ).first()
            if active_mem:
                return brand
            # Clear stale active_brand_id if membership was revoked
            user.active_brand_id = None
            db.commit()

    # 5. Fallback to any owned brand
    return db.query(Brand).filter(Brand.user_id == user.id).first()


def _user_owns_real_onboarded_company(user_id: str, db: Session) -> bool:
    """
    Check whether a user owns a genuinely onboarded company (website_url set and onboarding_complete=True),
    as opposed to an empty placeholder Brand stub created before being assigned as an Approver.
    """
    real_brand = db.query(Brand).filter(
        Brand.user_id == user_id,
        Brand.onboarding_complete == True,
        Brand.website_url != None,
        func.trim(Brand.website_url) != ""
    ).first()
    return bool(real_brand)


def is_approver_only_user(user: Optional[User], db: Session) -> bool:
    """
    Determine if an account is an Approver sub-account attached to a parent Creator user:
    - Approvers have NO standalone plan or category of their own.
    - Even if an empty placeholder Brand row existed from an earlier signup, if the user has an
      active/invited BrandMember(role='approver') on another Creator's brand (and no real onboarded
      website company of their own), they are strictly an Approver attached to that parent user.
    """
    if not user:
        return False
    if getattr(user, "role", "user") in ("admin", "support_admin"):
        return False

    if (getattr(user, "plan", "") or "").strip().lower() == "approver":
        return True

    clean_email = (user.email or "").strip().lower()
    approver_memberships = db.query(BrandMember).filter(
        (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
        BrandMember.role == "approver",
        BrandMember.status.in_(["active", "invited"])
    ).all()

    if not approver_memberships:
        return False

    # Check if any approver membership points to a parent brand owned by another user
    has_parent_brand = False
    for m in approver_memberships:
        if m.brand_id:
            b = db.query(Brand).filter(Brand.id == m.brand_id).first()
            if b and b.user_id != user.id:
                has_parent_brand = True
                break
        elif m.invited_by_user_id and m.invited_by_user_id != user.id:
            has_parent_brand = True
            break

    if not has_parent_brand:
        return False

    if _user_owns_real_onboarded_company(user.id, db):
        return False

    return True


def resolve_parent_creator(user: Optional[User], db: Session) -> Optional[User]:
    """
    For an Approver account (or user currently acting as an approver on a parent brand),
    resolve and return the parent Creator User account whose subscription governs access.
    Returns None if the user is acting on their own brand or has no parent creator.
    """
    if not user:
        return None
    if getattr(user, "role", "user") in ("admin", "support_admin"):
        return None

    clean_email = (user.email or "").strip().lower()

    # Check active_brand_id first if it belongs to another user (parent creator)
    if user.active_brand_id:
        active_brand = db.query(Brand).filter(Brand.id == user.active_brand_id).first()
        if active_brand and active_brand.user_id and active_brand.user_id != user.id:
            mem = db.query(BrandMember).filter(
                BrandMember.brand_id == active_brand.id,
                (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
                BrandMember.role == "approver",
                BrandMember.status.in_(["active", "invited"])
            ).first()
            if mem:
                return db.query(User).filter(User.id == active_brand.user_id).first()

    # If user owns a genuinely onboarded company of their own (and isn't an approver-only user), return None
    if not is_approver_only_user(user, db):
        return None

    # Dedicated Approver account: look up active/invited BrandMember -> Brand owner or inviter
    mem = db.query(BrandMember).filter(
        (BrandMember.user_id == user.id) | (func.lower(BrandMember.invited_email) == clean_email),
        BrandMember.role == "approver",
        BrandMember.status.in_(["active", "invited"])
    ).order_by(BrandMember.created_at.desc()).first()
    if not mem:
        return None

    if mem.brand_id:
        parent_brand = db.query(Brand).filter(Brand.id == mem.brand_id).first()
        if parent_brand and parent_brand.user_id:
            parent_user = db.query(User).filter(User.id == parent_brand.user_id).first()
            if parent_user:
                return parent_user

    if mem.invited_by_user_id:
        return db.query(User).filter(User.id == mem.invited_by_user_id).first()

    return None


def build_brand_kit_dict(brand: Brand) -> Dict[str, Any]:
    """Assemble a complete brand kit dictionary from brand columns."""
    return {
        "id": brand.id,
        "name": brand.name or brand.business_name,
        "business_name": brand.business_name or brand.name,
        "tagline": brand.tagline,
        "website_url": brand.website_url,
        "business_type": brand.business_type,
        "industry": brand.industry,
        "target_audience": brand.target_audience,
        "brand_tone": brand.brand_tone,
        "brand_voice": brand.brand_voice,
        "brand_personality": brand.brand_personality,
        "brand_keywords": brand.brand_keywords or [],
        "content_themes": brand.content_themes or [],
        "products_services": brand.products_services or brand.detected_products or [],
        "primary_color": brand.primary_color or "#1558C9",
        "secondary_color": brand.secondary_color or "#D4FF24",
        "colors": brand.colors or ["#1558C9", "#D4FF24"],
        "logo_url": brand.logo_url,
        "clean_logo_url": brand.clean_logo_url or brand.logo_url,
        "logo_style": brand.logo_style,
        "primary_font": brand.primary_font or "Plus Jakarta Sans",
        "secondary_font": brand.secondary_font or "Plus Jakarta Sans"
    }


def sync_brand_kit_to_columns(brand: Brand, kit: Dict[str, Any]) -> None:
    """Synchronize JSON brand_kit attributes onto individual Brand columns."""
    if "business_name" in kit and kit["business_name"]:
        brand.business_name = kit["business_name"]
        brand.name = kit["business_name"]
    elif "name" in kit and kit["name"]:
        brand.name = kit["name"]
        brand.business_name = kit["name"]

    if "tagline" in kit: brand.tagline = kit["tagline"]
    if "website_url" in kit: brand.website_url = kit["website_url"]
    if "business_type" in kit: brand.business_type = kit["business_type"]
    if "industry" in kit: brand.industry = kit["industry"]
    if "target_audience" in kit: brand.target_audience = kit["target_audience"]
    if "brand_tone" in kit: brand.brand_tone = kit["brand_tone"]
    if "brand_voice" in kit: brand.brand_voice = kit["brand_voice"]
    if "brand_personality" in kit: brand.brand_personality = kit["brand_personality"]
    if "brand_keywords" in kit: brand.brand_keywords = kit["brand_keywords"]
    if "content_themes" in kit: brand.content_themes = kit["content_themes"]
    if "products_services" in kit: brand.products_services = kit["products_services"]
    if "primary_color" in kit: brand.primary_color = kit["primary_color"]
    if "secondary_color" in kit: brand.secondary_color = kit["secondary_color"]
    if "colors" in kit: brand.colors = kit["colors"]
    if "logo_url" in kit: brand.logo_url = kit["logo_url"]
    if "clean_logo_url" in kit: brand.clean_logo_url = kit["clean_logo_url"]
    if "logo_style" in kit: brand.logo_style = kit["logo_style"]
    if "primary_font" in kit: brand.primary_font = kit["primary_font"]
    if "secondary_font" in kit: brand.secondary_font = kit["secondary_font"]

    # Store full JSON representation
    brand.brand_kit = build_brand_kit_dict(brand)
