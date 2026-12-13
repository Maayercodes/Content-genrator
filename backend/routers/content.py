from fastapi import APIRouter, Depends, HTTPException, Request, Query
from sqlalchemy.orm import Session
from datetime import date, datetime
from typing import List, Optional, Dict, Any
import uuid

from database import get_db
from models.models import (
    Brand, ContentIdea, GeneratedPost, SmartQuestion, UserAnswer,
    User, SessionVariant, Post, PlatformCopy, ScheduledPost,
    SocialAccount, PublishAttempt
)
import json
import logging
logger = logging.getLogger(__name__)
from models.schemas import (
    ContentGenerateRequest, GeneratedPostResponse,
    ContentBatchResponse
)
from middleware.auth import get_current_user
from middleware.limiter import limiter
from config import RATE_LIMIT_CONTENT_GEN
from services import gemini
from services.brand_service import resolve_user_brand

router = APIRouter(prefix="/content", tags=["content"])


@router.post("/generate", response_model=ContentBatchResponse)
@limiter.limit(RATE_LIMIT_CONTENT_GEN)
def generate_content(
    request: Request,
    req: ContentGenerateRequest,
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate content for multiple platforms.
    Uses brand profile + today's answered questions.
    """
    brand = resolve_user_brand(user, db, brand_id=brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="No brand found")

    from services.brand_service import get_user_brand_role
    if get_user_brand_role(user, brand.id, db) == "approver":
        raise HTTPException(status_code=403, detail="Approvers cannot generate new content. Only brand creators can generate content.")

    if brand.scan_status != "completed":
        raise HTTPException(status_code=400, detail="Brand scan not completed yet")

    # Build saved brand kit profile
    brand_profile = {
        "business_name": brand.business_name,
        "tagline": brand.tagline,
        "industry": brand.industry or brand.business_type,
        "target_audience": brand.target_audience,
        "brand_tone": brand.brand_tone,
        "brand_voice": brand.brand_voice,
        "brand_personality": brand.brand_personality,
        "brand_keywords": brand.brand_keywords or [],
        "content_themes": brand.content_themes or [],
        "products_services": brand.products_services or brand.detected_products or [],
        "colors": brand.colors or ["#1558C9", "#D4FF24"],
        "primary_color": brand.primary_color or "#1558C9",
        "secondary_color": brand.secondary_color or "#D4FF24",
    }

    # Get today's answers
    today = date.today()
    todays_questions = db.query(SmartQuestion).filter(
        SmartQuestion.user_id == user.id,
        SmartQuestion.date_for == today,
        SmartQuestion.is_answered == True,
    ).all()

    answers_data = []
    for q in todays_questions:
        answer = db.query(UserAnswer).filter(
            UserAnswer.question_id == q.id
        ).first()
        if answer:
            answers_data.append({
                "question": q.question_text,
                "answer": answer.answer_text,
            })

    # Create content idea
    idea = ContentIdea(
        user_id=user.id,
        brand_id=brand.id,
        idea_title=req.topic or "Daily Content",
        idea_description=f"Content generated from {len(answers_data)} answers",
        content_type="mixed",
        template_type="ai_generated",
        status="generating",
        week_of=today,
    )
    db.add(idea)
    db.commit()
    db.refresh(idea)

    # Generate for each platform
    posts = []
    for platform in req.platforms:
        try:
            content = gemini.generate_content(
                brand_profile=brand_profile,
                answers=answers_data,
                platform=platform,
                topic=req.topic,
            )

            post = GeneratedPost(
                idea_id=idea.id,
                user_id=user.id,
                brand_id=brand.id,
                platform=platform,
                caption=content.get("caption", ""),
                hashtags=content.get("hashtags", []),
                call_to_action=content.get("call_to_action", ""),
                posting_time_suggestion=content.get("posting_time_suggestion", ""),
                content_mix_type=content.get("content_mix_type", ""),
                status="draft",
            )
            db.add(post)
            posts.append(post)

        except Exception as e:
            # If one platform fails, continue with others
            post = GeneratedPost(
                idea_id=idea.id,
                user_id=user.id,
                brand_id=brand.id,
                platform=platform,
                caption=f"Error generating content: {str(e)}",
                status="failed",
            )
            db.add(post)
            posts.append(post)

    idea.status = "generated"
    db.commit()

    # Refresh posts to get IDs
    for post in posts:
        db.refresh(post)

    # Update user's post count
    user_obj = db.query(User).filter(User.id == user.id).first()
    if user_obj:
        user_obj.posts_used_this_month = (user_obj.posts_used_this_month or 0) + len(posts)
        db.commit()

    return ContentBatchResponse(
        idea_id=idea.id,
        idea_title=idea.idea_title,
        posts=[GeneratedPostResponse.model_validate(p) for p in posts],
    )


@router.get("/posts", response_model=List[GeneratedPostResponse])
def list_posts(
    platform: str = None,
    brand_id: Optional[str] = Query(None),
    limit: int = 20,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List generated posts, optionally filtered by platform and brand."""
    brand = resolve_user_brand(user, db, brand_id=brand_id)
    query = db.query(GeneratedPost).filter(GeneratedPost.user_id == user.id)

    if brand:
        query = query.filter(GeneratedPost.brand_id == brand.id)
    if platform:
        query = query.filter(GeneratedPost.platform == platform)

    posts = query.order_by(GeneratedPost.created_at.desc()).limit(limit).all()
    return posts


@router.get("/posts/{post_id}", response_model=GeneratedPostResponse)
def get_post(
    post_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get a single generated post."""
    post = db.query(GeneratedPost).filter(
        GeneratedPost.id == post_id,
        GeneratedPost.user_id == user.id,
    ).first()

    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    return post

# ─── Content History & Saved Templates Endpoints ──────────────────
from pydantic import BaseModel
from models.models import SavedTemplate

class SaveTemplateRequest(BaseModel):
    content_id: str
    platform: str
    custom_name: str

@router.get("/history")
async def get_content_history(
    page: int = 1,
    limit: int = 10,
    platform: Optional[str] = None,
    status: Optional[str] = "all",
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Return paginated list of parent posts (generations) with their child platform copies.
    - One row per generation.
    - Real first-line caption preview (no generic placeholders).
    - Status badges per platform.
    - Filter by platform and publication status ("all", "not_posted", "scheduled", "published").
    """
    offset = (page - 1) * limit

    # Query Post table
    post_query = db.query(Post).filter(Post.user_id == user.id)

    if platform and platform != "all":
        norm_p = platform.lower().replace("_post", "").replace("x", "twitter")
        post_query = post_query.join(PlatformCopy, PlatformCopy.post_id == Post.id).filter(
            PlatformCopy.platform.ilike(f"%{norm_p}%")
        ).distinct()

    if status and status != "all":
        if status == "not_posted":
            # Drafts, unscheduled, not yet published
            post_query = post_query.join(PlatformCopy, PlatformCopy.post_id == Post.id).filter(
                PlatformCopy.status.in_(["draft", "in_review", "approved", "pending"])
            ).distinct()
        elif status == "scheduled":
            post_query = post_query.join(PlatformCopy, PlatformCopy.post_id == Post.id).filter(
                PlatformCopy.status == "scheduled"
            ).distinct()
        elif status == "published":
            post_query = post_query.join(PlatformCopy, PlatformCopy.post_id == Post.id).filter(
                PlatformCopy.status == "published"
            ).distinct()

    total = post_query.count()
    posts = post_query.order_by(Post.created_at.desc()).offset(offset).limit(limit).all()

    # Fallback to ContentIdea if posts table is completely empty for this user
    if total == 0:
        idea_query = db.query(ContentIdea).filter(
            ContentIdea.user_id == user.id,
            ContentIdea.status == "generated"
        )
        total = idea_query.count()
        ideas = idea_query.order_by(ContentIdea.created_at.desc()).offset(offset).limit(limit).all()
        items = []
        for idea in ideas:
            ig_cap = ""
            li_cap = ""
            platforms = []
            img_url = None
            for p in idea.generated_posts:
                if not img_url and (p.post_image_url or p.story_image_url or p.banner_image_url):
                    img_url = p.post_image_url or p.story_image_url or p.banner_image_url
                if "instagram" in p.platform:
                    ig_cap = p.caption or ""
                    platforms.append("instagram")
                elif "linkedin" in p.platform:
                    li_cap = p.caption or ""
                    platforms.append("linkedin")
                elif "facebook" in p.platform:
                    platforms.append("facebook")
                elif "twitter" in p.platform:
                    platforms.append("twitter")
                elif "tiktok" in p.platform:
                    platforms.append("tiktok")

            first_line = ""
            for cap in [ig_cap, li_cap]:
                if cap and cap.strip():
                    lines = [l.strip() for l in cap.split("\n") if l.strip()]
                    if lines:
                        first_line = lines[0]
                        break

            items.append({
                "id": idea.id,
                "session_date": idea.created_at.date().isoformat() if idea.created_at else "",
                "session_theme": idea.idea_title,
                "title": idea.idea_title,
                "caption": first_line or "Daily Generation",
                "instagram_caption": ig_cap[:100],
                "linkedin_caption": li_cap[:100],
                "platforms_generated": list(set(platforms)),
                "platform_statuses": {p: "draft" for p in platforms},
                "copies": [],
                "image_url": img_url,
                "created_at": idea.created_at.isoformat() if idea.created_at else ""
            })
        return {
            "items": items,
            "total": total,
            "page": page,
            "has_more": (offset + len(ideas)) < total
        }

    items = []
    for post in posts:
        primary_img = None
        copies_list = []
        platforms_list = []
        platform_statuses = {}
        real_caption = ""

        for copy in post.platform_copies:
            if not primary_img and copy.image_url:
                primary_img = copy.image_url
            p_name = copy.platform.lower()
            platforms_list.append(p_name)
            platform_statuses[p_name] = copy.status or "draft"

            if not real_caption and copy.caption and copy.caption.strip():
                lines = [l.strip() for l in copy.caption.split("\n") if l.strip()]
                if lines:
                    real_caption = lines[0]

            copies_list.append({
                "id": copy.id,
                "platform": copy.platform,
                "caption": copy.caption or "",
                "hashtags": copy.hashtags or [],
                "image_url": copy.image_url,
                "aspect_ratio": copy.aspect_ratio,
                "status": copy.status or "draft",
                "scheduled_at": copy.scheduled_at.isoformat() if copy.scheduled_at else None,
                "external_post_id": copy.external_post_id,
                "permalink": copy.permalink,
                "error": copy.error
            })

        # Fallback to variant image if none on copy
        if not primary_img:
            var = db.query(SessionVariant).filter(
                SessionVariant.user_id == user.id,
                SessionVariant.brand_id == post.brand_id,
                SessionVariant.is_selected == True
            ).order_by(SessionVariant.created_at.desc()).first()
            if var and var.image_url:
                primary_img = var.image_url

        items.append({
            "id": post.id,
            "title": post.title or post.topic or "Daily Content",
            "session_theme": post.title or post.topic or "Daily Content",
            "caption": real_caption or f"Content generation for {post.title or 'social channels'}",
            "session_date": post.created_at.date().isoformat() if post.created_at else "",
            "status": post.status or "draft",
            "is_carousel": (post.source == "carousel"),
            "platforms_generated": list(dict.fromkeys(platforms_list)),
            "platform_statuses": platform_statuses,
            "copies": copies_list,
            "copies_count": len(copies_list),
            "image_url": primary_img,
            "created_at": post.created_at.isoformat() if post.created_at else ""
        })

    has_more = (offset + len(posts)) < total
    return {
        "items": items,
        "total": total,
        "page": page,
        "has_more": has_more
    }

@router.get("/history/{id}")
async def get_content_history_detail(
    id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return full detailed multi-platform output for one historical parent post."""
    post = db.query(Post).filter(
        Post.id == id,
        Post.user_id == user.id
    ).first()

    # If found via Post table:
    if post:
        primary_img = None
        for copy in post.platform_copies:
            if not primary_img and copy.image_url:
                primary_img = copy.image_url
                break

        if not primary_img:
            var = db.query(SessionVariant).filter(
                SessionVariant.user_id == user.id,
                SessionVariant.brand_id == post.brand_id,
                SessionVariant.is_selected == True
            ).order_by(SessionVariant.created_at.desc()).first()
            if var and var.image_url:
                primary_img = var.image_url

        content = {
            "id": post.id,
            "session_theme": post.title,
            "title": post.title,
            "image_url": primary_img,
            "created_at": post.created_at.isoformat() if post.created_at else "",
            "credits_used": post.credits_used,
            "platforms": {},
            "instagram_post": None,
            "instagram_story": None,
            "linkedin_post": None,
            "facebook_post": None,
            "twitter_post": None,
            "tiktok": None,
            "copies": [],
            "guidance": {
                "tip_of_day": f"Tailored content for {post.title}",
                "this_week_suggestion": "Optimal content calendar suggestion loaded.",
                "best_performing_type": "Multi-Platform Campaign"
            }
        }

        for copy in post.platform_copies:
            img = copy.image_url or primary_img
            p_data = {
                "id": copy.id,
                "copy_id": copy.id,
                "platform": copy.platform,
                "caption": copy.caption or "",
                "hashtags": copy.hashtags or [],
                "image_url": img,
                "aspect_ratio": copy.aspect_ratio or "1:1",
                "status": copy.status or "draft",
                "scheduled_at": copy.scheduled_at.isoformat() if copy.scheduled_at else None,
                "external_post_id": copy.external_post_id,
                "permalink": copy.permalink,
                "error": copy.error,
                "best_day": "Today",
                "best_time": "Optimal time"
            }
            content["copies"].append(p_data)
            p_key = copy.platform.lower()
            content["platforms"][p_key] = p_data

            if "instagram" in p_key:
                content["instagram_post"] = p_data
            elif "linkedin" in p_key:
                content["linkedin_post"] = p_data
            elif "facebook" in p_key:
                content["facebook_post"] = p_data
            elif "twitter" in p_key or "x" == p_key:
                content["twitter_post"] = p_data
            elif "tiktok" in p_key:
                content["tiktok"] = p_data

        # Fetch all image variants associated with this post (both selected and unselected)
        from models.models import PostImage
        img_rows = db.query(PostImage).filter(PostImage.post_id == post.id).order_by(PostImage.created_at.asc()).all()
        if not img_rows and post.session_id:
            sv_rows = db.query(SessionVariant).filter(SessionVariant.session_id == post.session_id).order_by(SessionVariant.variant_index.asc()).all()
            for sv in sv_rows:
                if sv.image_url:
                    pi = PostImage(
                        id=str(uuid.uuid4()),
                        post_id=post.id,
                        image_url=sv.image_url,
                        is_selected=bool(sv.is_selected),
                        expires_at=None,
                        created_at=datetime.utcnow()
                    )
                    db.add(pi)
                    img_rows.append(pi)
            if img_rows:
                db.commit()

        from services.approval_service import _ensure_post_image_accessible
        p_brand = db.query(Brand).filter(Brand.id == post.brand_id).first()
        p_col = (p_brand.primary_color if p_brand else None) or "#1558C9"
        s_col = (p_brand.secondary_color if p_brand else None) or "#D4FF24"

        content["image_variants"] = [
            {
                "id": img.id,
                "image_url": _ensure_post_image_accessible(img.image_url, post.title, p_col, s_col) or f"/api/media/posts/placeholder_{post.id}.png",
                "is_selected": bool(img.is_selected),
                "is_unused": not bool(img.is_selected)
            }
            for img in img_rows
        ]
        content["status"] = post.status or "draft"
        content["is_carousel"] = (post.source == "carousel")
        content["slide_count"] = len(img_rows) if post.source == "carousel" else None

        return content

    # Legacy fallback: query ContentIdea
    idea = db.query(ContentIdea).filter(
        ContentIdea.id == id,
        ContentIdea.user_id == user.id
    ).first()

    if not idea:
        raise HTTPException(status_code=404, detail="Content history session not found")

    primary_image_url = None
    for p in idea.generated_posts:
        if not primary_image_url and (p.post_image_url or p.story_image_url or p.banner_image_url):
            primary_image_url = p.post_image_url or p.story_image_url or p.banner_image_url
            break

    content = {
        "id": idea.id,
        "session_theme": idea.idea_title,
        "title": idea.idea_title,
        "image_url": primary_image_url,
        "instagram_post": None,
        "instagram_story": None,
        "linkedin_post": None,
        "facebook_post": None,
        "twitter_post": None,
        "tiktok": None,
        "platforms": {},
        "copies": [],
        "guidance": {
            "tip_of_day": idea.idea_description,
            "this_week_suggestion": "Optimal content calendar suggestion loaded.",
            "best_performing_type": idea.content_type
        }
    }

    for p in idea.generated_posts:
        img_url = p.post_image_url or p.story_image_url or p.banner_image_url or primary_image_url
        platform_data = {
            "id": p.id,
            "copy_id": p.id,
            "caption": p.caption or "",
            "hashtags": p.hashtags or [],
            "call_to_action": p.call_to_action,
            "image_url": img_url,
            "status": p.status or "draft"
        }
        if p.posting_time_suggestion:
            parts = p.posting_time_suggestion.split()
            platform_data["best_day"] = parts[0] if len(parts) > 0 else "Today"
            platform_data["best_time"] = " ".join(parts[1:]) if len(parts) > 1 else "Optimized time"

        plat = p.platform.lower()
        if "instagram_post" in plat or plat == "instagram":
            content["instagram_post"] = platform_data
            content["platforms"]["instagram"] = platform_data
        elif "linkedin" in plat:
            content["linkedin_post"] = platform_data
            content["platforms"]["linkedin"] = platform_data
        elif "facebook" in plat:
            content["facebook_post"] = platform_data
            content["platforms"]["facebook"] = platform_data
        elif "twitter" in plat:
            content["twitter_post"] = platform_data
            content["platforms"]["twitter"] = platform_data
        elif "tiktok" in plat:
            content["tiktok"] = platform_data
            content["platforms"]["tiktok"] = platform_data

        content["copies"].append(platform_data)

    return content

@router.delete("/posts/{post_id}/unused-images")
async def delete_unused_images(
    post_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Manually delete unselected/unused image variants for a post.
    Selected image is kept intact.
    """
    post = db.query(Post).filter(Post.id == post_id, Post.user_id == user.id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    from models.models import PostImage
    unused_images = db.query(PostImage).filter(
        PostImage.post_id == post.id,
        PostImage.is_selected == False
    ).all()

    count = len(unused_images)
    for img in unused_images:
        storage_service.delete_file(img.image_url)
        db.delete(img)

    db.commit()
    return {"status": "success", "deleted_count": count, "message": f"Deleted {count} unused images."}


class UpdatePostVariantSelectionRequest(BaseModel):
    variant_ids: List[str]


@router.post("/posts/{post_id}/select-variants")
async def update_post_variant_selection(
    post_id: str,
    req: UpdatePostVariantSelectionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Update selected image variant(s) (1 or both) for a post in Content History.
    If 2 variants are selected, generates and attaches a side-by-side composite image.
    """
    post = db.query(Post).filter(Post.id == post_id, Post.user_id == user.id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    if not req.variant_ids:
        raise HTTPException(status_code=400, detail="Please select at least one image variant.")

    from models.models import PostImage
    from services.storage import storage_service

    all_imgs = db.query(PostImage).filter(PostImage.post_id == post.id).order_by(PostImage.created_at.asc()).all()
    if not all_imgs:
        raise HTTPException(status_code=404, detail="No image variants found for this post")

    selected_urls = []
    for img in all_imgs:
        is_sel = img.id in req.variant_ids
        img.is_selected = is_sel
        if is_sel and img.image_url:
            selected_urls.append(img.image_url)

    if not selected_urls:
        all_imgs[0].is_selected = True
        selected_urls = [all_imgs[0].image_url]

    if post.source == "carousel" or len(selected_urls) > 2:
        effective_url = selected_urls[0]
    elif len(selected_urls) == 2:
        effective_url = storage_service.create_side_by_side_image(selected_urls) or selected_urls[0]
    else:
        effective_url = selected_urls[0]

    for copy in post.platform_copies:
        copy.image_url = effective_url
        copy.aspect_ratio = "9:16" if copy.platform in ("tiktok", "story") else ("16:9" if len(selected_urls) >= 2 else "1:1")
        copy.updated_at = datetime.utcnow()

    sched_rows = db.query(ScheduledPost).filter(ScheduledPost.post_id == post.id).all()
    for s in sched_rows:
        s.media_url = effective_url

    db.commit()

    return {
        "status": "success",
        "image_url": effective_url,
        "selected_image_urls": selected_urls,
        "image_variants": [
            {
                "id": img.id,
                "image_url": img.image_url,
                "is_selected": bool(img.is_selected),
                "is_unused": not bool(img.is_selected)
            }
            for img in all_imgs
        ]
    }

# ─── Per-Platform Actions: Publish, Schedule, Retry ────────────────────────
from pydantic import BaseModel

class ScheduleCopyRequest(BaseModel):
    scheduled_at: datetime

class PublishBatchRequest(BaseModel):
    copy_ids: List[str]
    force: Optional[bool] = False

@router.post("/copy/{copy_id}/publish")
async def publish_platform_copy(
    copy_id: str,
    force: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Publish a single platform copy live to its respective social platform API.
    Routes strictly through the ONE shared canonical publish service (execute_social_publish).
    RULES ENFORCED:
    - Status lifecycle: draft -> publishing -> published, or failed / needs_reconnect.
    - Status is marked 'published' ONLY after API returns a real external post ID and verified permalink.
    - If no account or token expired, status is marked 'needs_reconnect'.
    - Zero stubs/mock fallbacks.
    - All attempts logged to publish_attempts table.
    """
    from services.publishing.publish_service import execute_social_publish

    copy = db.query(PlatformCopy).join(Post).filter(
        PlatformCopy.id == copy_id,
        Post.user_id == user.id
    ).first()

    if not copy:
        raise HTTPException(status_code=404, detail="Platform copy not found")

    brand_id = copy.post.brand_id if copy.post else None

    # Enforce plan platform eligibility (e.g., Basic excludes X and TikTok)
    from services.plan_service import get_user_plan_limits, charge_x_publishing_credit, enforce_can_use_platform
    limits = get_user_plan_limits(db, user)
    if limits["is_trial"] and limits["trial_is_expired"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TRIAL_EXPIRED",
                "message": "Your 14-day free trial has expired or credits have been exhausted. Upgrade to continue publishing.",
                "upgrade_url": "/pricing"
            }
        )

    if copy.platform:
        enforce_can_use_platform(db, user, copy.platform, action="publish to")

    # X posting rules (Pro/Premium/Enterprise, +1 credit if post contains a link)
    if copy.platform and copy.platform.lower() in ("x", "twitter"):
        has_link = bool(copy.caption and ("http://" in copy.caption or "https://" in copy.caption))
        charge_x_publishing_credit(db, user, has_link=has_link, reference_id=copy.id)

    # Resolve carousel image URLs if multi-slide post
    image_urls = None
    if copy.post_id:
        from models.models import PostImage
        sel_imgs = db.query(PostImage).filter(
            PostImage.post_id == copy.post_id
        ).order_by(PostImage.created_at.asc()).all()
        active_imgs = [i for i in sel_imgs if i.is_selected] or sel_imgs
        if len(active_imgs) >= 2:
            image_urls = [i.image_url for i in active_imgs if i.image_url]
            if image_urls and not copy.image_url:
                copy.image_url = image_urls[0]

    # Call canonical shared publish service
    result = await execute_social_publish(
        db=db,
        platform=copy.platform,
        brand_id=brand_id,
        caption=copy.caption,
        image_url=copy.image_url,
        image_urls=image_urls,
        platform_copy_id=copy.id,
        force=force
    )

    if result.success and copy.status == "published":
        return {
            "success": True,
            "message": f"Successfully published live to {copy.platform.capitalize()}!",
            "copy_id": copy.id,
            "platform": copy.platform,
            "status": "published",
            "external_post_id": copy.external_post_id,
            "permalink": copy.permalink
        }
    else:
        raise HTTPException(
            status_code=400,
            detail={
                "message": result.error or "Publishing failed.",
                "status": copy.status,
                "platform": copy.platform,
                "error_code": result.error_code
            }
        )

@router.post("/publish-batch")
async def publish_batch_copies(
    req: PublishBatchRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Publish multiple platform copies in one action without disconnected platforms affecting connected ones."""
    results = []
    errors = []
    skipped_disconnected = []

    for c_id in req.copy_ids:
        try:
            res = await publish_platform_copy(copy_id=c_id, force=bool(req.force), user=user, db=db)
            results.append(res)
        except HTTPException as he:
            detail = he.detail if isinstance(he.detail, dict) else {"message": str(he.detail)}
            plat = (detail.get("platform") or "unknown").capitalize()
            if detail.get("status") == "needs_reconnect" or "not connected" in str(detail.get("message", "")).lower() or detail.get("error_code") == "ACCOUNT_DISCONNECTED":
                if plat not in skipped_disconnected:
                    skipped_disconnected.append(plat)
            errors.append({"copy_id": c_id, **detail})
        except Exception as e:
            errors.append({"copy_id": c_id, "message": str(e), "status": "failed"})

    published_platforms = [r.get("platform", "").capitalize() for r in results if r.get("platform")]

    return {
        "success": len(results) > 0 or len(skipped_disconnected) > 0,
        "published_count": len(results),
        "published_platforms": published_platforms,
        "skipped_disconnected": skipped_disconnected,
        "results": results,
        "errors": errors
    }

@router.get("/copy/{copy_id}/attempts")
def get_copy_publish_attempts(
    copy_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retrieve full audit history of publish attempts for a specific platform copy."""
    copy = db.query(PlatformCopy).join(Post).filter(
        PlatformCopy.id == copy_id,
        Post.user_id == user.id
    ).first()
    if not copy:
        raise HTTPException(status_code=404, detail="Platform copy not found")

    attempts = db.query(PublishAttempt).filter(
        PublishAttempt.platform_copy_id == copy_id
    ).order_by(PublishAttempt.created_at.desc()).all()

    return {
        "copy_id": copy_id,
        "platform": copy.platform,
        "current_status": copy.status,
        "attempts": [
            {
                "id": a.id,
                "status": a.status,
                "http_status": a.http_status,
                "error_code": a.error_code,
                "error_message": a.error_message,
                "duration_ms": a.duration_ms,
                "external_post_id": a.external_post_id,
                "permalink": a.permalink,
                "created_at": a.created_at.isoformat() if a.created_at else None
            }
            for a in attempts
        ]
    }

@router.post("/copy/{copy_id}/reset")
def reset_platform_copy_status(
    copy_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Reset a failed or needs_reconnect copy back to draft status."""
    copy = db.query(PlatformCopy).join(Post).filter(
        PlatformCopy.id == copy_id,
        Post.user_id == user.id
    ).first()
    if not copy:
        raise HTTPException(status_code=404, detail="Platform copy not found")

    copy.status = "draft"
    copy.error = None
    copy.updated_at = datetime.utcnow()
    db.commit()
    return {"success": True, "copy_id": copy.id, "status": "draft"}

@router.post("/copy/{copy_id}/schedule")
async def schedule_platform_copy(
    copy_id: str,
    req: ScheduleCopyRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Schedule a platform copy for a specific date/time."""
    copy = db.query(PlatformCopy).join(Post).filter(
        PlatformCopy.id == copy_id,
        Post.user_id == user.id
    ).first()

    if not copy:
        raise HTTPException(status_code=404, detail="Platform copy not found")

    brand_id = copy.post.brand_id if copy.post else None
    brand = db.query(Brand).filter(Brand.id == brand_id).first() if brand_id else None
    requires_approval = bool(brand and brand.require_approval)

    copy.status = "in_review" if requires_approval else "scheduled"
    copy.scheduled_at = req.scheduled_at
    copy.updated_at = datetime.utcnow()

    if requires_approval and copy.post:
        copy.post.status = "in_review"

    # Also add or update ScheduledPost in calendar
    if brand_id:
        existing_sched = db.query(ScheduledPost).filter(ScheduledPost.platform_copy_id == copy.id).first()
        sched_status = "In Review" if requires_approval else "Scheduled"
        if existing_sched:
            existing_sched.scheduled_at = req.scheduled_at
            existing_sched.status = sched_status
            existing_sched.caption = copy.caption
            existing_sched.media_url = copy.image_url
        else:
            sched = ScheduledPost(
                id=str(uuid.uuid4()),
                brand_id=brand_id,
                post_id=copy.post_id,
                platform_copy_id=copy.id,
                platform=copy.platform,
                caption=copy.caption,
                media_url=copy.image_url,
                scheduled_at=req.scheduled_at,
                status=sched_status
            )
            db.add(sched)

    db.commit()

    return {
        "success": True,
        "message": f"Scheduled for {copy.platform.capitalize()} on {req.scheduled_at.strftime('%b %d at %I:%M %p')}.",
        "copy_id": copy.id,
        "platform": copy.platform,
        "status": copy.status,
        "scheduled_at": copy.scheduled_at.isoformat()
    }

@router.post("/copy/{copy_id}/retry")
async def retry_platform_copy(
    copy_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Retry a failed platform copy or reset to draft."""
    copy = db.query(PlatformCopy).join(Post).filter(
        PlatformCopy.id == copy_id,
        Post.user_id == user.id
    ).first()

    if not copy:
        raise HTTPException(status_code=404, detail="Platform copy not found")

    copy.status = "draft"
    copy.error = None
    copy.updated_at = datetime.utcnow()
    db.commit()

    return {
        "success": True,
        "message": f"Reset status to draft for {copy.platform.capitalize()}.",
        "copy_id": copy.id,
        "platform": copy.platform,
        "status": copy.status
    }

@router.post("/save-template")
async def save_template(
    req: SaveTemplateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Save a specific caption as a template for future reuse."""
    post = db.query(GeneratedPost).filter(
        GeneratedPost.id == req.content_id,
        GeneratedPost.user_id == user.id
    ).first()
    
    if not post:
        post = db.query(GeneratedPost).filter(
            GeneratedPost.idea_id == req.content_id,
            GeneratedPost.platform == req.platform,
            GeneratedPost.user_id == user.id
        ).first()
        
    if not post:
        raise HTTPException(status_code=404, detail="Original content post not found")
        
    template = SavedTemplate(
        user_id=user.id,
        content_id=req.content_id,
        platform=req.platform,
        custom_name=req.custom_name,
        caption=post.caption,
        hashtags=post.hashtags
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    
    return {
        "success": True,
        "message": "Template saved successfully!",
        "template": {
            "id": template.id,
            "custom_name": template.custom_name,
            "platform": template.platform,
            "caption": template.caption,
            "hashtags": template.hashtags
        }
    }

@router.get("/templates")
async def get_templates(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return user's saved templates."""
    templates = db.query(SavedTemplate).filter(
        SavedTemplate.user_id == user.id
    ).order_by(SavedTemplate.created_at.desc()).all()
    
    return [
        {
            "id": t.id,
            "content_id": t.content_id,
            "platform": t.platform,
            "custom_name": t.custom_name,
            "caption": t.caption,
            "hashtags": t.hashtags or [],
            "created_at": t.created_at.isoformat() if t.created_at else ""
        } for t in templates
    ]

# ─── Image Generation Endpoint ─────────────────────────────────────
class GenerateImagesRequest(BaseModel):
    prompt: str
    post_text: str
    cta: str = ""
    resolution: Optional[str] = "1K"
    idempotency_key: Optional[str] = None
    mock_test_mode: Optional[bool] = False

@router.post("/generate-images")
async def generate_images_endpoint(
    req: GenerateImagesRequest,
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate branded social media graphics with resolution-based credit validation (1K=1, 2K=2, 4K=4).
    """
    from services.plan_service import enforce_can_generate_post
    from services.credit_service import normalize_image_resolution, get_resolution_credit_cost, deduct_post_credit, get_user_credit_balance

    try:
        norm_res = normalize_image_resolution(req.resolution)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail={"code": "INVALID_RESOLUTION", "message": str(ve)})

    res_cost = enforce_can_generate_post(db, user, resolution=norm_res)

    brand = resolve_user_brand(user, db, brand_id=brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="No brand found")

    ref_key = (req.idempotency_key or "").strip() or f"gen_img_{uuid.uuid4().hex[:12]}"
    if req.idempotency_key and req.idempotency_key.strip():
        from models.models import CreditLedger
        existing_entry = db.query(CreditLedger).filter(
            CreditLedger.user_id == user.id,
            CreditLedger.reference_id == ref_key,
            CreditLedger.delta < 0
        ).first()
        if existing_entry:
            bal_now = get_user_credit_balance(user.id, db)["balance"]
            return {
                "success": True,
                "resolution": norm_res,
                "credits_deducted": 0,
                "credits_remaining": bal_now,
                "idempotent_replay": True,
                "images": {
                    "instagram_post": "/api/media/posts/idempotent.png",
                    "instagram_story": "/api/media/posts/idempotent.png",
                    "linkedin": "/api/media/posts/idempotent.png",
                    "facebook": "/api/media/posts/idempotent.png",
                }
            }

    brand_profile = {
        "business_name": brand.business_name,
        "business_type": brand.business_type,
        "colors": brand.colors or [],
        "primary_color": brand.primary_color,
        "logo_style": brand.logo_style,
        "brand_tone": brand.brand_tone,
        "logo_url": brand.logo_url
    }

    results = {}
    platforms = [
        ('instagram_post', 'instagram'),
        ('instagram_story', 'story'),
        ('linkedin', 'linkedin'),
        ('facebook', 'facebook')
    ]

    # 1. Generate single shared AI background at selected resolution (1K, 2K, or 4K)
    from services.nano_banana_generator import nano_banana_generator
    from services.storage import storage_service
    try:
        if req.mock_test_mode or os.getenv("MOCK_IMAGE_GENERATION", "false").lower() in ("true", "1", "yes"):
            fb_bytes = storage_service.generate_fallback_image(
                brand_profile=brand_profile,
                headline=f"{req.prompt[:40]} ({norm_res})",
                subtext=req.post_text[:80],
                cta=req.cta
            )
            shared_bg_url = storage_service.upload_image(fb_bytes, f"mock_img_{norm_res}_{uuid.uuid4().hex[:8]}.png")
        else:
            shared_bg_url = await nano_banana_generator.generate_background(
                brand_profile=brand_profile,
                daily_context={"topic": req.prompt, "focus": req.post_text},
                aspect_ratio="1:1",
                user_id=user.id,
                brand_id=brand.id,
                resolution=norm_res,
                db=db
            )
    except Exception as bg_err:
        logger.error(f"Failed to generate shared background: {bg_err}")
        shared_bg_url = None

    if not shared_bg_url:
        shared_bg_url = ""

    credits_deducted = 0
    if shared_bg_url:
        ok = deduct_post_credit(
            user_id=user.id,
            reference_id=ref_key,
            db=db,
            reason=f"image_generation:{norm_res}",
            amount=float(res_cost)
        )
        if not ok:
            raise HTTPException(status_code=402, detail="Insufficient credits for image generation.")
        credits_deducted = 0 if (getattr(user, "is_non_payment", False) or getattr(user, "role", "user") in ("admin", "support_admin")) else res_cost

    for platform_key, _ in platforms:
        results[platform_key] = shared_bg_url

    bal_after = get_user_credit_balance(user.id, db)["balance"]
    return {
        "success": True,
        "resolution": norm_res,
        "credits_deducted": credits_deducted,
        "credits_remaining": bal_after,
        "images": results
    }



# ═══════════════════════════════════════════════════════════
# PLAYWRIGHT HTML/CSS CAROUSEL & TEMPLATE GENERATION
# ═══════════════════════════════════════════════════════════
from models.schemas import (
    CarouselGenerateRequest,
    CarouselResponse,
    TemplateRenderRequest,
    TemplateRenderResponse
)
from services.carousel_generator import carousel_generator
from services.image_generator import image_generator
from services.storage import storage_service
import uuid


@router.post("/carousel", response_model=CarouselResponse)
async def generate_carousel(
    req: CarouselGenerateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Generate an ordered 3-7 slide social carousel (Hook, Points, CTA)
    rendered to high-resolution PNGs via Playwright HTML/CSS templates.
    """
    brand = db.query(Brand).filter(Brand.user_id == user.id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand profile not found")

    brand_profile = {
        "business_name": brand.business_name,
        "tagline": brand.tagline,
        "industry": brand.industry or brand.business_type,
        "target_audience": brand.target_audience,
        "brand_tone": brand.brand_tone,
        "colors": brand.colors or ["#1558C9", "#D4FF24"],
        "primary_color": brand.primary_color or "#1558C9",
        "secondary_color": brand.secondary_color or "#D4FF24",
        "logo_url": brand.logo_url,
        "clean_logo_url": brand.clean_logo_url or brand.logo_url,
        "website_url": brand.website_url,
        "brand_handle": f"@{brand.business_name.lower().replace(' ', '')}"
    }

    try:
        result = await carousel_generator.generate_carousel(
            topic=req.topic,
            brand_profile=brand_profile,
            slide_count=req.slide_count or 5,
            aspect_ratio=req.aspect_ratio or "1:1",
            custom_cta=req.custom_cta
        )
        return result
    except Exception as e:
        logger.error(f"Carousel generation error: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to generate carousel: {str(e)}")


@router.get("/templates")
def list_available_templates():
    """
    List the 6 available HTML/CSS templates with supported aspect ratios and descriptions.
    """
    return {
        "templates": [
            {
                "id": "quote",
                "name": "Minimalist Bold Quote / Statement",
                "aspect_ratios": ["1:1", "4:5", "9:16"],
                "best_for": "Author quotes, contrarian viewpoints, mindset shift posts",
                "supported_keys": ["headline", "subtext", "author_name", "author_title", "cta", "category"]
            },
            {
                "id": "stat",
                "name": "Stat & Metric Highlight",
                "aspect_ratios": ["1:1", "4:5"],
                "best_for": "Case study proof, benchmark reports, numerical gains",
                "supported_keys": ["stat_value", "headline", "description", "metric_label", "source", "cta", "category"]
            },
            {
                "id": "checklist",
                "name": "Actionable Checklist & Value Stack",
                "aspect_ratios": ["4:5", "1:1"],
                "best_for": "Step-by-step checklists, audit items, actionable advice",
                "supported_keys": ["eyebrow", "headline", "items", "cta", "category"]
            },
            {
                "id": "before_after",
                "name": "Comparison Split (Old Way vs New Way)",
                "aspect_ratios": ["1:1", "4:5"],
                "best_for": "Positioning teardowns, methodology comparison, problem vs solution",
                "supported_keys": ["headline", "old_label", "old_points", "new_label", "new_points", "cta"]
            },
            {
                "id": "announcement",
                "name": "Full-Bleed Announcement Hero / Story",
                "aspect_ratios": ["9:16", "1:1"],
                "best_for": "Feature launches, event promos, vertical mobile stories & reels",
                "supported_keys": ["eyebrow", "headline", "subtext", "feature_title", "feature_desc", "cta"]
            },
            {
                "id": "process",
                "name": "Framework & 3-Step Process",
                "aspect_ratios": ["1:1", "4:5"],
                "best_for": "Thought leadership frameworks, blueprints, roadmap explainers",
                "supported_keys": ["eyebrow", "headline", "steps", "cta", "category"]
            }
        ]
    }


@router.post("/templates/render", response_model=TemplateRenderResponse)
async def render_template_post(
    req: TemplateRenderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Render any of the 6 HTML/CSS templates on-demand to PNG via Playwright.
    """
    brand = db.query(Brand).filter(Brand.user_id == user.id).first()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand profile not found")

    brand_profile = {
        "business_name": brand.business_name,
        "tagline": brand.tagline,
        "industry": brand.industry or brand.business_type,
        "brand_tone": brand.brand_tone,
        "colors": brand.colors or ["#1558C9", "#D4FF24"],
        "primary_color": brand.primary_color or "#1558C9",
        "secondary_color": brand.secondary_color or "#D4FF24",
        "logo_url": brand.logo_url,
        "clean_logo_url": brand.clean_logo_url or brand.logo_url,
        "website_url": brand.website_url,
        "brand_handle": f"@{brand.business_name.lower().replace(' ', '')}"
    }

    try:
        from services.image_generator import ASPECT_RATIO_DIMENSIONS
        aspect = req.aspect_ratio or "1:1"
        width, height = ASPECT_RATIO_DIMENSIONS.get(aspect, (1080, 1080))

        context = {
            "brand_name": brand_profile["business_name"],
            "brand_tagline": brand_profile["tagline"],
            "brand_handle": brand_profile["brand_handle"],
            "brand_logo": brand_profile["clean_logo_url"],
            "website_url": brand_profile["website_url"],
            "headline": req.headline or f"Mastering {brand_profile['industry']}",
            "subtext": req.subtext or "",
            "cta": req.cta or "Learn More",
            "category": req.category or "STRATEGY",
            "colors": brand_profile["colors"],
            "primary_color": brand_profile["primary_color"],
            "secondary_color": brand_profile["secondary_color"],
            **(req.extra_data or {})
        }

        png_bytes = await image_generator.render_template(
            template_name=req.template_name,
            context=context,
            aspect_ratio=aspect,
            width=width,
            height=height
        )

        filename = f"tpl_{req.template_name}_{aspect.replace(':', 'x')}_{uuid.uuid4().hex[:8]}.png"
        image_url = storage_service.upload_image(png_bytes, filename)

        return {
            "success": True,
            "template_name": req.template_name,
            "aspect_ratio": aspect,
            "image_url": image_url,
            "dimensions": {"width": width, "height": height}
        }

    except Exception as e:
        logger.error(f"Template rendering failed: {e}")
        raise HTTPException(status_code=500, detail=f"Template render error: {str(e)}")
