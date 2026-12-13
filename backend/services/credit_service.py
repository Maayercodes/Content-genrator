"""
Authoritative Credit Ledger Service for Brandflux.
Currency: "credits" (1 credit = 1K image resolution; 2K = 2 credits; 4K = 4 credits).
Atomic, idempotent credit deduction, refunding, and subscription billing-cycle monthly reset.
"""
import calendar
import uuid
import logging
from datetime import datetime
from typing import Dict, Any, Optional, List
from sqlalchemy.orm import Session
from sqlalchemy import func
from models.models import User, CreditLedger, Plan

logger = logging.getLogger("credit_service")

RESOLUTION_CREDIT_MAP: Dict[str, int] = {
    "1K": 1,
    "2K": 2,
    "4K": 4,
}

PAID_SUBSCRIPTION_PLANS = ("basic", "pro", "premium", "enterprise", "starter", "growth")


def normalize_plan_key(plan_name: Optional[str]) -> str:
    clean = (plan_name or "trial").lower().strip()
    if clean == "free":
        return "trial"
    if clean == "starter":
        return "basic"
    if clean == "growth":
        return "pro"
    if clean == "agency":
        return "enterprise"
    return clean


def normalize_image_resolution(resolution: Optional[str]) -> str:
    """
    Validate and normalize requested image resolution.
    Defaults to '1K' when omitted; raises ValueError for unsupported values.
    """
    if resolution is None or str(resolution).strip() == "":
        return "1K"
    clean = str(resolution).strip().upper()
    if clean not in RESOLUTION_CREDIT_MAP:
        raise ValueError(f"Unsupported image resolution '{resolution}'. Supported resolutions are 1K, 2K, and 4K.")
    return clean


def get_resolution_credit_cost(resolution: Optional[str]) -> int:
    """
    Return exact credit cost for the selected image resolution:
    1K -> 1 credit, 2K -> 2 credits, 4K -> 4 credits.
    """
    norm = normalize_image_resolution(resolution)
    return RESOLUTION_CREDIT_MAP[norm]


def add_billing_months(dt: datetime, months: int = 1) -> datetime:
    """Advance a datetime by N calendar months preserving billing anchor day and time."""
    total_month = (dt.month - 1) + months
    year = dt.year + (total_month // 12)
    month = (total_month % 12) + 1
    max_day = calendar.monthrange(year, month)[1]
    day = min(dt.day, max_day)
    return dt.replace(year=year, month=month, day=day)


def get_plan_quota(plan_name: str, db: Session) -> int:
    clean = normalize_plan_key(plan_name)
    p = db.query(Plan).filter(Plan.id == clean).first()
    if not p and plan_name:
        p = db.query(Plan).filter(Plan.id == plan_name.lower().strip()).first()
    if p:
        return int(p.credits)
    defaults = {
        "trial": 15,
        "basic": 300,
        "pro": 700,
        "premium": 1500,
        "enterprise": 3000,
    }
    return defaults.get(clean, 300)


def get_user_monthly_quota(user: User, db: Session) -> int:
    """Return authoritative monthly credit allocation for a user (respecting Enterprise custom credits)."""
    custom_credits = getattr(user, "custom_monthly_credits", None)
    if custom_credits is not None and int(custom_credits) > 0:
        return int(custom_credits)
    return get_plan_quota(user.plan, db)


def get_current_period_start(user: Optional[User] = None) -> datetime:
    """Returns the start of the user's current billing period (or current calendar month in UTC)."""
    if user and getattr(user, "current_period_start", None):
        return user.current_period_start
    now = datetime.utcnow()
    return datetime(now.year, now.month, 1)


def ensure_user_ledger_initialized(user: User, db: Session, now: Optional[datetime] = None):
    """Ensures customer user has an initial grant and billing period initialized (never for admins or approvers)."""
    if not user:
        return
    if getattr(user, "role", "user") in ("admin", "support_admin"):
        return
    from services.brand_service import is_approver_only_user
    if is_approver_only_user(user, db):
        return

    now_dt = now or datetime.utcnow()
    raw_plan = (user.plan or "trial").lower().strip()
    clean_plan = normalize_plan_key(raw_plan)

    # Initialize billing cycle dates for paid plans if missing
    if clean_plan in ("basic", "pro", "premium", "enterprise") and not getattr(user, "current_period_end", None):
        anchor = getattr(user, "subscription_started_at", None) or getattr(user, "approved_at", None) or user.created_at or now_dt
        if not getattr(user, "subscription_started_at", None):
            user.subscription_started_at = anchor
        p_start = getattr(user, "current_period_start", None) or anchor
        p_end = add_billing_months(p_start, 1)
        user.current_period_start = p_start
        user.current_period_end = p_end
        db.commit()

    count = db.query(CreditLedger).filter(CreditLedger.user_id == user.id).count()
    if count == 0:
        quota = get_user_monthly_quota(user, db)
        entry = CreditLedger(
            id=str(uuid.uuid4()),
            user_id=user.id,
            delta=float(quota),
            reason="monthly_grant",
            reference_id="auto_init",
            created_at=now_dt
        )
        db.add(entry)
        db.commit()


def check_and_reset_monthly_credits(user: User, db: Session, now: Optional[datetime] = None) -> bool:
    """
    Automatic subscription billing-cycle monthly credit reset:
    - Applies to active paid subscriptions (Basic, Pro, Premium, Enterprise).
    - When now >= user.current_period_end:
      1. Expires ALL unused credits from the previous billing period (no carryover / accumulation).
      2. Allocates the full monthly credit allocation of the active subscription plan.
      3. Advances current_period_start and current_period_end to the active billing month.
      4. Resets monthly usage counters.
    - Idempotent per billing cycle boundary.
    Returns True if a billing reset occurred, False otherwise.
    """
    if not user:
        return False
    if getattr(user, "is_non_payment", False) or getattr(user, "role", "user") in ("admin", "support_admin"):
        return False
    if getattr(user, "is_deleted", False) or getattr(user, "is_suspended", False):
        return False

    clean_plan = normalize_plan_key(user.plan)
    if clean_plan not in ("basic", "pro", "premium", "enterprise"):
        return False

    now_dt = now or datetime.utcnow()
    ensure_user_ledger_initialized(user, db, now=now_dt)

    period_start = getattr(user, "current_period_start", None)
    period_end = getattr(user, "current_period_end", None)
    if not period_start or not period_end:
        return False

    if now_dt < period_end:
        return False

    # Advance billing window to the active cycle containing now_dt
    anchor = getattr(user, "subscription_started_at", None) or period_start
    months_elapsed = max(1, (now_dt.year - anchor.year) * 12 + (now_dt.month - anchor.month))
    new_start = add_billing_months(anchor, months_elapsed)
    while new_start > now_dt and months_elapsed > 1:
        months_elapsed -= 1
        new_start = add_billing_months(anchor, months_elapsed)
    new_end = add_billing_months(new_start, 1)
    while new_end <= now_dt:
        months_elapsed += 1
        new_start = add_billing_months(anchor, months_elapsed)
        new_end = add_billing_months(new_start, 1)

    cycle_ref = f"billing_reset:{user.id}:{new_start.strftime('%Y%m%d%H%M%S')}"
    existing_reset = db.query(CreditLedger).filter(
        CreditLedger.user_id == user.id,
        CreditLedger.reference_id == cycle_ref
    ).first()
    if existing_reset:
        user.current_period_start = new_start
        user.current_period_end = new_end
        db.commit()
        return False

    # 1. Expire any remaining unused credits (strictly no rollover)
    current_balance = float(
        db.query(func.coalesce(func.sum(CreditLedger.delta), 0.0)).filter(
            CreditLedger.user_id == user.id
        ).scalar() or 0.0
    )
    if abs(current_balance) > 1e-6:
        expire_reason = "monthly_expiry" if current_balance > 0 else "monthly_balance_clear"
        db.add(CreditLedger(
            id=str(uuid.uuid4()),
            user_id=user.id,
            delta=-current_balance,
            reason=expire_reason,
            reference_id=f"{cycle_ref}:expire",
            created_at=now_dt
        ))

    # 2. Allocate exact monthly quota for the new billing month
    monthly_quota = get_user_monthly_quota(user, db)
    db.add(CreditLedger(
        id=str(uuid.uuid4()),
        user_id=user.id,
        delta=float(monthly_quota),
        reason="monthly_grant",
        reference_id=cycle_ref,
        created_at=now_dt
    ))

    # 3. Update user billing window & reset monthly counters
    user.current_period_start = new_start
    user.current_period_end = new_end
    user.posts_used_this_month = 0
    user.rerolls_used_this_month = 0
    user.x_posts_used_this_month = 0
    db.commit()

    logger.info(
        f"🔄 Monthly billing reset completed for user {user.id} ({clean_plan}): "
        f"expired {max(0.0, current_balance)} unused credits, allocated {monthly_quota} fresh credits "
        f"(cycle {new_start.isoformat()} -> {new_end.isoformat()})"
    )
    return True


def process_all_due_monthly_resets(db: Session, now: Optional[datetime] = None) -> int:
    """Scan all active paid subscribers whose billing cycle has rolled over and reset their credits."""
    now_dt = now or datetime.utcnow()
    due_users = db.query(User).filter(
        User.is_deleted == False,
        User.is_suspended == False,
        User.is_non_payment == False,
        User.current_period_end != None,
        User.current_period_end <= now_dt
    ).all()
    reset_count = 0
    for u in due_users:
        try:
            if check_and_reset_monthly_credits(u, db, now=now_dt):
                reset_count += 1
        except Exception as err:
            logger.error(f"Error resetting monthly credits for user {u.id}: {err}")
            db.rollback()
    return reset_count


def activate_user_subscription(
    user: User,
    new_plan_id: str,
    reference_id: str,
    db: Session,
    custom_credits: Optional[int] = None,
    now: Optional[datetime] = None
) -> Dict[str, Any]:
    """
    Activate or switch a user's subscription plan and initialize a fresh 1-month billing cycle
    with the exact plan credit allocation (expiring prior unused trial/cycle credits so the
    subscriber receives the exact monthly allocation).
    """
    now_dt = now or datetime.utcnow()
    clean_plan = normalize_plan_key(new_plan_id)
    user.plan = clean_plan
    user.upgrade_requested_plan = None

    if custom_credits is not None and custom_credits >= 0:
        if clean_plan == "enterprise":
            user.custom_monthly_credits = int(custom_credits)
        target_quota = int(custom_credits)
    else:
        if clean_plan != "enterprise":
            user.custom_monthly_credits = None
        target_quota = get_user_monthly_quota(user, db)

    user.subscription_started_at = now_dt
    user.current_period_start = now_dt
    user.current_period_end = add_billing_months(now_dt, 1)
    user.posts_used_this_month = 0
    user.rerolls_used_this_month = 0
    user.x_posts_used_this_month = 0

    # Clear prior balance so new subscription starts with exact target_quota
    current_balance = float(
        db.query(func.coalesce(func.sum(CreditLedger.delta), 0.0)).filter(
            CreditLedger.user_id == user.id
        ).scalar() or 0.0
    )
    if abs(current_balance) > 1e-6:
        db.add(CreditLedger(
            id=str(uuid.uuid4()),
            user_id=user.id,
            delta=-current_balance,
            reason="plan_transition_expiry",
            reference_id=f"{reference_id}:clear",
            created_at=now_dt
        ))

    if target_quota > 0:
        db.add(CreditLedger(
            id=str(uuid.uuid4()),
            user_id=user.id,
            delta=float(target_quota),
            reason=f"plan_activation:{clean_plan}",
            reference_id=reference_id,
            created_at=now_dt
        ))

    db.commit()
    return {
        "plan": clean_plan,
        "credits_allocated": target_quota,
        "current_period_start": user.current_period_start.isoformat(),
        "current_period_end": user.current_period_end.isoformat(),
    }


def sync_ledger_for_plan_upgrade(user: User, new_plan_id: str, reference_id: str, db: Session):
    """Activate subscription billing cycle and allocate exact monthly plan quota."""
    return activate_user_subscription(user=user, new_plan_id=new_plan_id, reference_id=reference_id, db=db)


def get_user_credit_balance(user_id: str, db: Session, now: Optional[datetime] = None) -> Dict[str, Any]:
    """
    Computes credits balance from credit_ledger after running any due billing-cycle monthly reset.
    """
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return {
            "balance": 0,
            "quota": 300,
            "used_this_period": 0,
            "percentage_remaining": 0.0,
            "is_low_balance": False,
            "is_zero_balance": True,
            "currency": "credits",
            "resolution_costs": RESOLUTION_CREDIT_MAP,
            "history": []
        }

    # Complimentary / Non-payment Enterprise accounts have unlimited credits under Enterprise
    if getattr(user, "is_non_payment", False):
        return {
            "balance": 999999,
            "quota": 999999,
            "used_this_period": 0,
            "percentage_remaining": 100.0,
            "is_low_balance": False,
            "is_zero_balance": False,
            "is_non_payment": True,
            "currency": "credits",
            "plan": "Enterprise",
            "resolution_costs": RESOLUTION_CREDIT_MAP,
            "history": []
        }

    # Approvers have no independent credits, subscription plan, or generation quota;
    # they operate strictly under their parent Creator user's subscription.
    from services.brand_service import is_approver_only_user, resolve_parent_creator
    if is_approver_only_user(user, db):
        parent = resolve_parent_creator(user, db)
        return {
            "balance": 0,
            "quota": 0,
            "used_this_period": 0,
            "percentage_remaining": 0.0,
            "is_low_balance": False,
            "is_zero_balance": True,
            "is_approver": True,
            "parent_user_id": parent.id if parent else None,
            "parent_user_email": parent.email if parent else None,
            "plan": None,
            "currency": "credits",
            "resolution_costs": RESOLUTION_CREDIT_MAP,
            "history": []
        }

    ensure_user_ledger_initialized(user, db, now=now)
    check_and_reset_monthly_credits(user, db, now=now)

    total_balance = db.query(func.coalesce(func.sum(CreditLedger.delta), 0.0)).filter(
        CreditLedger.user_id == user_id
    ).scalar() or 0.0

    quota = get_user_monthly_quota(user, db)
    period_start = get_current_period_start(user)

    # Actual usage deductions in current billing period (exclude expiry adjustments)
    used_this_period = db.query(func.coalesce(func.sum(CreditLedger.delta), 0.0)).filter(
        CreditLedger.user_id == user_id,
        CreditLedger.delta < 0,
        ~CreditLedger.reason.in_(["monthly_expiry", "plan_transition_expiry", "monthly_balance_clear"]),
        CreditLedger.created_at >= period_start
    ).scalar() or 0.0
    used_this_period = abs(float(used_this_period))

    computed_balance = max(0.0, float(total_balance))
    percentage_remaining = round((computed_balance / quota * 100) if quota > 0 else 0.0, 1)
    is_low_balance = (percentage_remaining <= 20.0 and computed_balance > 0) or (computed_balance <= 4 and quota > 4 and computed_balance > 0)
    is_zero_balance = computed_balance <= 0

    history_entries = db.query(CreditLedger).filter(
        CreditLedger.user_id == user_id
    ).order_by(CreditLedger.created_at.desc()).limit(25).all()

    history: List[Dict[str, Any]] = [
        {
            "id": entry.id,
            "delta": entry.delta,
            "reason": entry.reason,
            "reference_id": entry.reference_id,
            "created_at": entry.created_at.isoformat() if entry.created_at else None
        }
        for entry in history_entries
    ]

    clean_plan = normalize_plan_key(user.plan)
    return {
        "balance": int(computed_balance) if computed_balance.is_integer() else round(computed_balance, 2),
        "quota": int(quota),
        "used_this_period": int(used_this_period) if used_this_period.is_integer() else round(used_this_period, 2),
        "percentage_remaining": percentage_remaining,
        "is_low_balance": is_low_balance,
        "is_zero_balance": is_zero_balance,
        "currency": "credits",
        "plan": clean_plan.capitalize(),
        "current_period_start": user.current_period_start.isoformat() if getattr(user, "current_period_start", None) else period_start.isoformat(),
        "current_period_end": user.current_period_end.isoformat() if getattr(user, "current_period_end", None) else None,
        "resolution_costs": RESOLUTION_CREDIT_MAP,
        "history": history
    }


def deduct_post_credit(
    user_id: str,
    reference_id: str,
    db: Session,
    reason: str = "post_generation",
    amount: float = 1.0
) -> bool:
    """
    Atomic & Idempotent deduction of credits (e.g. 1 for 1K, 2 for 2K, 4 for 4K, 0.5 for re-roll).
    - Rejects non-positive amounts.
    - If reference_id has already been deducted, returns True immediately (idempotency).
    - If user has insufficient balance (< amount), returns False.
    """
    if amount <= 0:
        raise ValueError("Credit deduction amount must be positive.")

    user_obj = db.query(User).filter(User.id == user_id).first()
    if user_obj and (getattr(user_obj, "is_non_payment", False) or getattr(user_obj, "role", "user") in ("admin", "support_admin")):
        return True

    if reference_id:
        existing = db.query(CreditLedger).filter(
            CreditLedger.user_id == user_id,
            CreditLedger.reference_id == reference_id,
            CreditLedger.delta < 0
        ).first()
        if existing:
            logger.info(f"Credits already deducted for ref {reference_id}, skipping duplicate deduction.")
            return True

    balance_info = get_user_credit_balance(user_id, db)
    if balance_info["balance"] < amount:
        logger.warning(f"User {user_id} has insufficient credits ({balance_info['balance']} < {amount})")
        return False

    entry = CreditLedger(
        id=str(uuid.uuid4()),
        user_id=user_id,
        delta=-float(amount),
        reason=reason,
        reference_id=reference_id,
        created_at=datetime.utcnow()
    )
    db.add(entry)

    user = db.query(User).filter(User.id == user_id).first()
    if user:
        user.posts_used_this_month = (user.posts_used_this_month or 0) + 1

    db.commit()
    logger.info(
        f"Deducted {amount} credit(s) for user {user_id}, ref {reference_id} ({reason}). "
        f"New balance: {balance_info['balance'] - amount}"
    )
    return True


def deduct_resolution_credits(
    user_id: str,
    reference_id: str,
    resolution: Optional[str],
    db: Session,
    reason_prefix: str = "image_generation"
) -> int:
    """
    Validate resolution ('1K', '2K', '4K') and deduct the corresponding credits (1, 2, or 4)
    atomically and idempotently. Raises ValueError if resolution is invalid or balance is insufficient.
    Returns the integer credit cost deducted.
    """
    norm_res = normalize_image_resolution(resolution)
    cost = get_resolution_credit_cost(norm_res)
    ok = deduct_post_credit(
        user_id=user_id,
        reference_id=reference_id,
        db=db,
        reason=f"{reason_prefix}:{norm_res}",
        amount=float(cost)
    )
    if not ok:
        raise PermissionError(f"Insufficient credits for {norm_res} image generation ({cost} credits required).")
    return cost


def refund_post_credit(user_id: str, reference_id: str, reason: str, db: Session) -> bool:
    """
    Atomic & Idempotent refund of credits previously deducted for reference_id.
    """
    refund_reason = f"generation_refund:{reason}"
    existing_refund = db.query(CreditLedger).filter(
        CreditLedger.user_id == user_id,
        CreditLedger.reference_id == reference_id,
        CreditLedger.reason == refund_reason
    ).first()
    if existing_refund:
        logger.info(f"Refund already applied for ref {reference_id}, skipping.")
        return True

    deduction = db.query(CreditLedger).filter(
        CreditLedger.user_id == user_id,
        CreditLedger.reference_id == reference_id,
        CreditLedger.delta < 0
    ).first()
    if not deduction:
        logger.warning(f"No deduction found to refund for ref {reference_id}")
        return False

    refund_amount = abs(float(deduction.delta))
    refund_entry = CreditLedger(
        id=str(uuid.uuid4()),
        user_id=user_id,
        delta=refund_amount,
        reason=refund_reason,
        reference_id=reference_id,
        created_at=datetime.utcnow()
    )
    db.add(refund_entry)

    user = db.query(User).filter(User.id == user_id).first()
    if user and user.posts_used_this_month:
        user.posts_used_this_month = max(0, user.posts_used_this_month - 1)

    db.commit()
    logger.info(f"Refunded {refund_amount} credit(s) for user {user_id}, reference_id {reference_id}")
    return True


def grant_credit_pack(user_id: str, amount: int, reason: str, reference_id: Optional[str], db: Session) -> float:
    """Adds bonus or purchased credits to user's ledger."""
    entry = CreditLedger(
        id=str(uuid.uuid4()),
        user_id=user_id,
        delta=float(amount),
        reason=reason,
        reference_id=reference_id or f"pack_{uuid.uuid4().hex[:8]}",
        created_at=datetime.utcnow()
    )
    db.add(entry)
    db.commit()
    balance_info = get_user_credit_balance(user_id, db)
    return balance_info["balance"]
