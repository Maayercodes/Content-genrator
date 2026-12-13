from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone
from typing import List, Optional
from pydantic import BaseModel
import uuid

from database import get_db
from models.models import Brand, User, ScheduledPost, Post, PlatformCopy
from models.schemas import (
    ScheduledPostCreate,
    ScheduledPostUpdate,
    ScheduledPostResponse
)
from middleware.auth import get_current_user
from services.brand_service import resolve_user_brand

router = APIRouter(prefix="/calendar", tags=["calendar"])


def _to_naive_utc(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize timezone-aware datetimes to naive UTC for consistent SQLite comparisons."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


@router.get("/scheduler-status")
def get_scheduler_status(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return live status of the background scheduling and publishing automation engine."""
    from services.scheduler import scheduler
    now = datetime.utcnow()
    pending_count = db.query(ScheduledPost).filter(
        ScheduledPost.status.in_(["Scheduled", "scheduled"])
    ).count()
    due_now_count = db.query(ScheduledPost).filter(
        ScheduledPost.scheduled_at <= now,
        ScheduledPost.status.in_(["Scheduled", "scheduled"])
    ).count()
    jobs = [
        {
            "id": j.id,
            "name": j.name,
            "next_run_time": j.next_run_time.isoformat() if j.next_run_time else None
        }
        for j in scheduler.get_jobs()
    ]
    return {
        "scheduler_running": bool(scheduler.running),
        "jobs": jobs,
        "pending_scheduled_posts": pending_count,
        "due_now_posts": due_now_count,
        "server_time_utc": now.isoformat()
    }


@router.get("/posts", response_model=List[ScheduledPostResponse])
def get_scheduled_posts(
    start_date: Optional[datetime] = Query(None, description="Filter from start date"),
    end_date: Optional[datetime] = Query(None, description="Filter to end date"),
    platform: Optional[str] = Query(None, description="Filter by platform"),
    status: Optional[str] = Query(None, description="Filter by status (Draft, Scheduled, Publishing, Published, Failed)"),
    brand_id: Optional[str] = Query(None, description="Filter by brand"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Retrieve all scheduled posts for the authenticated user's brand.
    Supports range filtering for month/week calendar view queries.
    """
    brand = resolve_user_brand(user, db, brand_id=brand_id)
    if not brand:
        return []

    query = db.query(ScheduledPost).filter(ScheduledPost.brand_id == brand.id)

    if start_date and isinstance(start_date, datetime):
        query = query.filter(ScheduledPost.scheduled_at >= start_date)
    if end_date and isinstance(end_date, datetime):
        query = query.filter(ScheduledPost.scheduled_at <= end_date)
    if platform and isinstance(platform, str):
        query = query.filter(ScheduledPost.platform == platform)
    if status and isinstance(status, str):
        query = query.filter(ScheduledPost.status == status)

    posts = query.order_by(ScheduledPost.scheduled_at.asc()).all()
    return posts

    return posts


@router.post("/posts", response_model=ScheduledPostResponse)
def create_scheduled_post(
    req: ScheduledPostCreate,
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new scheduled post in the calendar."""
    brand = resolve_user_brand(user, db, brand_id=brand_id)
    if not brand:
        brand = Brand(user_id=user.id, business_name=user.full_name or "My Brand", name=user.full_name or "My Brand")
        db.add(brand)
        db.commit()
        db.refresh(brand)
        user.active_brand_id = brand.id
        db.commit()

    from services.plan_service import enforce_can_use_platform
    enforce_can_use_platform(db, user, req.platform, action="schedule posts on")

    valid_statuses = {"Draft", "Scheduled", "Publishing", "Published", "Failed"}
    normalized_status = req.status.capitalize() if req.status else "Draft"
    if normalized_status not in valid_statuses:
        normalized_status = "Draft"

    norm_dt = _to_naive_utc(req.scheduled_at)
    post = ScheduledPost(
        id=str(uuid.uuid4()),
        brand_id=brand.id,
        post_id=req.post_id,
        platform_copy_id=req.platform_copy_id,
        platform=req.platform,
        caption=req.caption,
        media_url=req.media_url,
        scheduled_at=norm_dt,
        status=normalized_status
    )
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


@router.get("/posts/{post_id}", response_model=ScheduledPostResponse)
def get_single_scheduled_post(
    post_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve details of a single scheduled post (accessible by Brand Creator and Brand Approver)."""
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")

    brand = resolve_user_brand(user, db, brand_id=post.brand_id)
    if not brand or brand.id != post.brand_id:
        raise HTTPException(status_code=404, detail="Scheduled post not found")
    return post


@router.put("/posts/{post_id}", response_model=ScheduledPostResponse)
@router.patch("/posts/{post_id}", response_model=ScheduledPostResponse)
def update_scheduled_post(
    post_id: str,
    req: ScheduledPostUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update a scheduled post (accessible by Brand Creator and Brand Approver).
    Supports rescheduling via drag-and-drop or editing content via side drawer.
    """
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")

    brand = resolve_user_brand(user, db, brand_id=post.brand_id)
    if not brand or brand.id != post.brand_id:
        raise HTTPException(status_code=404, detail="Scheduled post not found")

    update_data = req.model_dump(exclude_unset=True)
    if req.platform:
        from services.plan_service import enforce_can_use_platform
        enforce_can_use_platform(db, user, req.platform, action="schedule posts on")

    # Capitalize status if passed
    if "status" in update_data and update_data["status"]:
        valid_statuses = {"Draft", "Scheduled", "Publishing", "Published", "Failed"}
        cap = update_data["status"].capitalize()
        if cap in valid_statuses:
            update_data["status"] = cap

    if "scheduled_at" in update_data and update_data["scheduled_at"]:
        update_data["scheduled_at"] = _to_naive_utc(update_data["scheduled_at"])

    content_changed = any(k in update_data for k in ["caption", "media_url", "scheduled_at", "platform_copies"])
    for field, val in update_data.items():
        setattr(post, field, val)

    # Rule: Any edit after approval returns the post to in_review when approval required
    brand = db.query(Brand).filter(Brand.id == post.brand_id).first()
    if brand and brand.require_approval and content_changed:
        post.status = "In Review"
        post.approved_version_hash = None
        if post.post_id:
            parent = db.query(Post).filter(Post.id == post.post_id).first()
            if parent:
                parent.status = "in_review"
                parent.approved_version_hash = None

    post.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(post)
    return post


class BatchScheduledPostCreate(BaseModel):
    platforms: List[str]
    caption: Optional[str] = None
    media_url: Optional[str] = None
    scheduled_at: datetime
    status: Optional[str] = "Scheduled"
    post_id: Optional[str] = None
    platform_copy_id: Optional[str] = None
    platform_copies: Optional[dict] = None
    hashtags: Optional[List[str]] = None


@router.post("/posts/batch")
def create_scheduled_posts_batch(
    req: BatchScheduledPostCreate,
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Schedule across multiple platforms simultaneously in one click."""
    from services.publishing.publish_service import validate_social_account_connection

    brand = resolve_user_brand(user, db, brand_id=brand_id)
    if not brand:
        brand = Brand(user_id=user.id, business_name=user.full_name or "My Brand", name=user.full_name or "My Brand")
        db.add(brand)
        db.commit()
        db.refresh(brand)
        user.active_brand_id = brand.id
        db.commit()

    if not req.platforms:
        raise HTTPException(status_code=400, detail="Select at least one platform to schedule.")

    created_posts = []
    disconnected_messages = []
    valid_statuses = {"Draft", "Scheduled", "Publishing", "Published", "Failed"}
    normalized_status = req.status.capitalize() if req.status else "Scheduled"
    if normalized_status not in valid_statuses:
        normalized_status = "Scheduled"

    norm_scheduled_at = _to_naive_utc(req.scheduled_at) or datetime.utcnow()

    from services.plan_service import enforce_can_use_platform
    for plat in req.platforms:
        enforce_can_use_platform(db, user, plat.strip().lower(), action="schedule posts on")

    for plat in req.platforms:
        clean_plat = plat.strip().lower()
        if normalized_status == "Scheduled":
            _, conn_err = validate_social_account_connection(db, brand.id, clean_plat)
            if conn_err:
                disconnected_messages.append(conn_err)

        # Resolve per-platform caption & hashtags if platform_copies provided
        plat_caption = req.caption or ""
        plat_hashtags = req.hashtags or []
        if req.platform_copies and isinstance(req.platform_copies, dict):
            alt_key = "instagram_post" if clean_plat in ("instagram", "instagram_post") else (
                "linkedin_post" if clean_plat == "linkedin" else (
                    "facebook_post" if clean_plat == "facebook" else (
                        "twitter_post" if clean_plat in ("twitter", "x") else clean_plat
                    )
                )
            )
            copy_obj = req.platform_copies.get(clean_plat) or req.platform_copies.get(alt_key)
            if isinstance(copy_obj, dict):
                plat_caption = copy_obj.get("caption") or plat_caption
                plat_hashtags = copy_obj.get("hashtags") or plat_hashtags

        if plat_hashtags and isinstance(plat_hashtags, list) and plat_caption and "#" not in plat_caption:
            tag_str = " ".join(t if str(t).startswith("#") else f"#{t}" for t in plat_hashtags if t)
            if tag_str:
                plat_caption = f"{plat_caption.strip()}\n\n{tag_str}"

        linked_copy_id = req.platform_copy_id
        if req.post_id and not linked_copy_id:
            norm_p = (
                "instagram" if clean_plat.startswith("instagram") else
                "twitter" if clean_plat in ("x", "twitter_post", "twitter") else
                "linkedin" if clean_plat.startswith("linkedin") else
                clean_plat
            )
            matched_copy = db.query(PlatformCopy).filter(
                PlatformCopy.post_id == req.post_id,
                PlatformCopy.platform == norm_p
            ).first()
            if matched_copy:
                linked_copy_id = matched_copy.id
                matched_copy.status = "scheduled"
                matched_copy.scheduled_at = norm_scheduled_at

        post = ScheduledPost(
            id=str(uuid.uuid4()),
            brand_id=brand.id,
            post_id=req.post_id,
            platform_copy_id=linked_copy_id,
            platform=clean_plat,
            caption=plat_caption,
            media_url=req.media_url,
            scheduled_at=norm_scheduled_at,
            status=normalized_status
        )
        db.add(post)
        created_posts.append(post)

    db.commit()
    for p in created_posts:
        db.refresh(p)

    return {
        "status": "success",
        "count": len(created_posts),
        "disconnected_messages": disconnected_messages,
        "posts": [
            {
                "id": p.id,
                "platform": p.platform,
                "scheduled_at": p.scheduled_at.isoformat() if p.scheduled_at else None,
                "status": p.status
            }
            for p in created_posts
        ]
    }


@router.post("/posts/{post_id}/publish-now")
async def publish_scheduled_post_now(
    post_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Immediately publish a scheduled post live without waiting."""
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")

    brand = resolve_user_brand(user, db, brand_id=post.brand_id)
    if not brand:
        raise HTTPException(status_code=403, detail="You do not have access to this scheduled post.")

    from services.publishing.publish_service import execute_social_publish
    post.status = "Publishing"
    db.commit()

    result = await execute_social_publish(
        db=db,
        platform=post.platform,
        brand_id=post.brand_id,
        caption=post.caption,
        image_url=post.media_url,
        platform_copy_id=post.platform_copy_id,
        scheduled_post_id=post.id
    )

    if result.success:
        return {
            "status": "published",
            "message": f"Successfully published live to {post.platform.capitalize()}!",
            "external_post_id": result.external_post_id,
            "permalink": result.permalink
        }
    else:
        raise HTTPException(
            status_code=400,
            detail={
                "message": result.error or "Publishing failed.",
                "status": post.status,
                "platform": post.platform,
                "error_code": result.error_code
            }
        )


@router.delete("/posts/{post_id}")
def delete_scheduled_post(
    post_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a post from the calendar schedule (accessible by Brand Creator and Brand Approver)."""
    post = db.query(ScheduledPost).filter(ScheduledPost.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Scheduled post not found")

    brand = resolve_user_brand(user, db, brand_id=post.brand_id)
    if not brand or brand.id != post.brand_id:
        raise HTTPException(status_code=404, detail="Scheduled post not found")

    db.delete(post)
    db.commit()
    return {"status": "success", "message": "Scheduled post deleted", "id": post_id}

