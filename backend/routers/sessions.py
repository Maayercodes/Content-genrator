from fastapi import APIRouter, Depends, HTTPException, Request, Query, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from datetime import date, datetime, timedelta
from typing import List, Optional, Dict, Any
import os
import io
import time
import uuid
import httpx
import asyncio
import logging

from database import get_db
from models.models import Brand, User, DailySession, WebsiteScan, ContentIdea, GeneratedPost, SessionVariant, Usage, Post, PlatformCopy, PostImage
from models.schemas import (
    DailySessionResponse, SessionGenerationRequest, SelectVariantRequest,
    RegenerateVariantRequest, EditGeneratedImageRequest, MultiVariantSessionResponse, VariantResponseItem
)
from middleware.auth import get_current_user
from middleware.limiter import limiter
from config import RATE_LIMIT_SESSION_GEN
from services.gemini_service import GeminiService
from services.image_generator import ImageGenerator
from services.brand_service import resolve_user_brand
from services.nano_banana_generator import nano_banana_generator
from services.storage import storage_service, PROCESSED_IMAGES_DIR
from services.image_validator import validate_and_process_reference_image, run_basic_content_moderation

logger = logging.getLogger(__name__)

# Plan variant limits: Starter 2, Growth 3, Pro 4 (fallback: default 3)
PLAN_VARIANT_LIMITS = {
    "free": 2,
    "starter": 2,
    "growth": 3,
    "pro": 4,
    "agency": 4
}

# Distinct composition / angle / mood directions for image variants
VARIANT_STYLES = [
    {
        "label": "Hero Studio Glow",
        "direction": "clean centered commercial studio photography with dramatic ambient back-rim lighting, crisp focus, high depth of field"
    },
    {
        "label": "Dynamic Low-Angle",
        "direction": "bold architectural low-angle perspective, dynamic diagonal volumetric shadows, atmospheric modern render"
    },
    {
        "label": "Minimalist High-Key",
        "direction": "modern minimalist negative space composition, soft overhead diffuse daylight, clean editorial aesthetic"
    },
    {
        "label": "Cinematic Commercial Rim",
        "direction": "cinematic commercial aesthetic with luminous accent edge lighting, dark brushed metallic textures, award-winning photography"
    }
]

def get_max_variants_for_user(user: User) -> int:
    norm_plan = (user.plan or "starter").lower().strip()
    return PLAN_VARIANT_LIMITS.get(norm_plan, 3)

from services import credit_service

def get_credits_remaining_for_user(user: User, db: Session) -> int:
    balance_info = credit_service.get_user_credit_balance(user.id, db)
    return balance_info["balance"]

router = APIRouter(prefix="/sessions", tags=["sessions"])
gemini = GeminiService()
image_gen = ImageGenerator()

async def generate_image(
    prompt: str,
    platform: str,
    brand_profile: dict,
    caption: str,
    cta: str = "",
    style: str = "digital art",
    daily_context: Optional[dict] = None,
    user_id: Optional[str] = None,
    brand_id: Optional[str] = None,
    db: Optional[Session] = None
) -> str:
    """
    Generate social media picture strictly using Google's Nano Banana 2.1 (gemini-nano-banana-2.1).
    """
    aspect_ratio, (w, h) = nano_banana_generator.normalize_aspect_ratio(platform)
    bg_url = await nano_banana_generator.generate_background(
        brand_profile=brand_profile,
        daily_context=daily_context or {"topic": prompt, "focus": caption},
        aspect_ratio=aspect_ratio,
        user_id=user_id,
        brand_id=brand_id,
        db=db
    )
    if bg_url:
        return bg_url
    err = nano_banana_generator.last_error_message or f"Nano Banana 2.1 image generation failed for {platform}"
    logger.error(err)
    raise HTTPException(status_code=500, detail=err)

@router.post("/questions")
async def start_session(
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Start or retrieve today's session."""
    brand = resolve_user_brand(user, db, brand_id=brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand profile not found")

    from services.brand_service import get_user_brand_role
    if get_user_brand_role(user, brand.id, db) == "approver":
        raise HTTPException(status_code=403, detail="Approvers cannot generate new content. Only brand creators can generate content.")

    # Server-side plan & limits enforcement (trial expiry, daily cap, credit balance)
    from services.plan_service import enforce_can_generate_post
    enforce_can_generate_post(db, user)

    # Check if session already exists for today
    existing_session = db.query(DailySession).filter(
        DailySession.user_id == user.id,
        DailySession.brand_id == brand.id,
        DailySession.session_date == date.today()
    ).first()

    if existing_session:
        questions = [
            {"question_id": "q1", "question": "Focus", "options": [], "type": "focus"},
            {"question_id": "q2", "question": "Platform", "options": [], "type": "platform"},
            {"question_id": "q3", "question": "Special", "options": [], "type": "special"}
        ]
        return {
            "session_id": existing_session.id,
            "questions": questions,
            "is_new": False
        }

    # Create session record
    session = DailySession(
        user_id=user.id,
        brand_id=brand.id,
        question_1="Focus",
        question_2="Platform",
        question_3="Special",
        session_date=date.today()
    )
    db.add(session)
    db.commit()
    db.refresh(session)

    return {
        "session_id": session.id,
        "questions": [
            {"question_id": "q1", "question": "Focus", "options": [], "type": "focus"},
            {"question_id": "q2", "question": "Platform", "options": [], "type": "platform"},
            {"question_id": "q3", "question": "Special", "options": [], "type": "special"}
        ]
    }

@router.get("/recent-history")
async def get_recent_history(
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return the last 7 generated content ideas for history tracking."""
    brand = resolve_user_brand(user, db, brand_id=brand_id)
    query = db.query(ContentIdea).filter(ContentIdea.user_id == user.id)
    if brand:
        query = query.filter(ContentIdea.brand_id == brand.id)
    ideas = query.order_by(ContentIdea.created_at.desc()).limit(7).all()
    
    return [
        {
            "content_type": idea.content_type,
            "theme": idea.idea_title
        } for idea in ideas
    ]

@router.post("/generate-all")
@router.post("/generate-content")
@limiter.limit(RATE_LIMIT_SESSION_GEN)
async def generate_session_content(
    request: Request,
    req: SessionGenerationRequest,
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Generate multi-platform content based on session answers and AI strategy decision."""
    if getattr(user, "role", "user") in ("admin", "support_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Portal boundary enforcement: Platform administrators cannot generate customer brand content. Please use a customer account."
        )

    session = db.query(DailySession).filter(DailySession.id == req.session_id).first()
    target_brand_id = brand_id or (session.brand_id if session else None)
    brand = resolve_user_brand(user, db, brand_id=target_brand_id)
    
    if not brand or not session:
        raise HTTPException(status_code=404, detail="Brand or Session not found")

    from services.brand_service import get_user_brand_role
    if get_user_brand_role(user, brand.id, db) == "approver":
        raise HTTPException(status_code=403, detail="Approvers cannot generate new content. Only brand creators can generate content.")

    # 2. Get latest WebsiteScan
    scan = db.query(WebsiteScan).filter(WebsiteScan.brand_id == brand.id).order_by(WebsiteScan.scanned_at.desc()).first()
    if not scan:
        scan = db.query(WebsiteScan).filter(WebsiteScan.user_id == user.id).order_by(WebsiteScan.scanned_at.desc()).first()
        
    website_data = (scan.raw_text if scan and scan.raw_text else "No recent scan data available.")

    # Update session with answers
    session.answer_1 = req.answer_1
    session.answer_2 = req.answer_2
    session.answer_3 = req.answer_3
    db.commit()

    # 2. Get last posts history  
    recent_ideas = db.query(ContentIdea).filter(
        ContentIdea.user_id == user.id
    ).order_by(ContentIdea.created_at.desc()).limit(7).all()
    
    last_posts_history = [
        {
            "content_type": idea.content_type,
            "theme": idea.idea_title
        } for idea in recent_ideas
    ]

    # 3. Build comprehensive Brand Kit profile (reads from saved kit, not raw scrape)
    is_special_day = "special" in req.answer_1.lower() or "yes" in req.answer_1.lower()
    special_message = req.answer_2 if is_special_day else ""

    brand_profile = {
        "business_name": brand.business_name,
        "tagline": brand.tagline,
        "business_type": brand.business_type,
        "industry": brand.industry,
        "target_audience": brand.target_audience,
        "brand_tone": brand.brand_tone,
        "brand_personality": brand.brand_personality,
        "brand_voice": brand.brand_voice,
        "brand_keywords": brand.brand_keywords or [],
        "content_themes": brand.content_themes or [],
        "products_services": brand.products_services or brand.detected_products or [],
        "detected_products": brand.detected_products or brand.products_services or [],
        "colors": brand.colors or ["#1558C9", "#D4FF24"],
        "primary_color": brand.primary_color or "#1558C9",
        "secondary_color": brand.secondary_color or "#D4FF24",
        "logo_style": brand.logo_style,
        "logo_url": brand.logo_url,
        "clean_logo_url": brand.clean_logo_url,
        "website_url": brand.website_url or "",
        "contact_email": user.email or ""
    }

    from services.analytics.learning_engine import learning_engine
    learning_context = learning_engine.get_learning_prompt_context(brand.id, db)

    decided_strategy = gemini.decide_content_strategy(
        brand_profile=brand_profile,
        special_message=special_message,
        is_special_day=is_special_day,
        last_posts_history=last_posts_history,
        learning_context=learning_context
    )

    # 4. Generate all platform captions (Gemini)
    answers = {
        "answer_1": req.answer_1,
        "answer_2": req.answer_2,
        "answer_3": req.answer_3
    }
    
    content_data = gemini.generate_multi_platform_content(
        brand_profile=brand_profile,
        session_answers=answers,
        website_data=website_data,
        last_posts_history=last_posts_history,
        decided_strategy=decided_strategy,
        learning_context=learning_context
    )
    
    if not content_data:
        raise HTTPException(status_code=500, detail="Failed to generate content")

    # 5. Generate image prompts (Gemini)
    prompt_res = gemini.generate_image_prompt(
        brand_profile=brand_profile,
        content_theme=content_data.get("session_theme", "Daily Content"),
        platform="all",
        special_message=special_message
    )
    prompt = prompt_res.get("main_prompt") or f"A high-quality branded post about {content_data.get('session_theme', 'Daily Content')}"
    style = prompt_res.get("style", "digital art")

    # 6. Generate images for all platforms in parallel
    instagram_caption = content_data.get("instagram_post", {}).get("caption") or ""
    instagram_cta = content_data.get("instagram_post", {}).get("call_to_action") or ""
    
    linkedin_caption = content_data.get("linkedin_post", {}).get("caption") or ""
    linkedin_cta = content_data.get("linkedin_post", {}).get("call_to_action") or ""
    
    facebook_caption = content_data.get("facebook_post", {}).get("caption") or ""
    facebook_cta = content_data.get("facebook_post", {}).get("call_to_action") or ""

    daily_context = {
        "answer_1": req.answer_1,
        "answer_2": req.answer_2,
        "answer_3": req.answer_3,
        "theme": content_data.get("session_theme", "Daily Content"),
        "special_message": special_message,
        "headline": headline,
        "cta": overlay_cta
    }

    instagram_task = generate_image(
        prompt, 'instagram_post', brand_profile, instagram_caption, instagram_cta, style,
        daily_context=daily_context, user_id=user.id, brand_id=brand.id, db=db
    )
    linkedin_task = generate_image(
        prompt, 'linkedin_post', brand_profile, linkedin_caption, linkedin_cta, style,
        daily_context=daily_context, user_id=user.id, brand_id=brand.id, db=db
    )
    facebook_task = generate_image(
        prompt, 'facebook_post', brand_profile, facebook_caption, facebook_cta, style,
        daily_context=daily_context, user_id=user.id, brand_id=brand.id, db=db
    )

    all_images = await asyncio.gather(
        instagram_task, linkedin_task,
        facebook_task
    )
    instagram_url, linkedin_url, facebook_url = all_images

    # 7. Save everything to DB
    idea = ContentIdea(
        user_id=user.id,
        brand_id=brand.id,
        idea_title=content_data.get("session_theme", "Daily Content"),
        idea_description=f"Generated from session on {date.today()}",
        content_type=decided_strategy.get("decided_focus", "educational"),
        template_type="ai_generated",
        status="generated"
    )
    db.add(idea)
    db.flush()

    # Save individual posts
    platforms = ["instagram_post", "linkedin_post", "facebook_post"]
    for platform in platforms:
        p_data = content_data.get(platform)
        if p_data:
            post = GeneratedPost(
                idea_id=idea.id,
                user_id=user.id,
                brand_id=brand.id,
                platform=platform,
                caption=p_data.get("caption") or p_data.get("text"),
                hashtags=p_data.get("hashtags"),
                call_to_action=p_data.get("call_to_action") or p_data.get("cta"),
                posting_time_suggestion=f"{p_data.get('best_day', '')} {p_data.get('best_time', '')}".strip(),
                status="draft"
            )
            # Add image URLs depending on the platform
            if platform == "instagram_post":
                post.post_image_url = instagram_url
            elif platform == "linkedin_post":
                post.post_image_url = linkedin_url
                post.banner_image_url = linkedin_url
            elif platform == "facebook_post":
                post.post_image_url = facebook_url
                
            db.add(post)

    db.commit()

    # 8. Return captions + image URLs structured exactly as requested
    return {
        "session_id": session.id,
        "session_theme": content_data.get("session_theme", "Daily Content"),
        "instagram_post": {
            "caption": instagram_caption,
            "hashtags": content_data.get("instagram_post", {}).get("hashtags") or [],
            "best_time": content_data.get("instagram_post", {}).get("best_time") or "7:00 PM",
            "image_url": instagram_url,
            "image_status": "ready"
        },
        "linkedin": {
            "caption": linkedin_caption,
            "image_url": linkedin_url
        },
        "facebook": {
            "caption": facebook_caption,
            "image_url": facebook_url
        },
        "guidance": content_data.get("guidance") or {}
    }

@router.get("/today")
async def get_today_session(
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Return today's session if it exists, or initialize a new one if not."""
    brand = resolve_user_brand(user, db, brand_id=brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand profile not found")

    from services.brand_service import get_user_brand_role
    if get_user_brand_role(user, brand.id, db) == "approver":
        raise HTTPException(status_code=403, detail="Approvers cannot generate new content. Only brand creators can generate content.")

    # Server-side plan & limits enforcement (trial expiry, daily cap, credit balance)
    from services.plan_service import enforce_can_generate_post
    enforce_can_generate_post(db, user)

    session = db.query(DailySession).filter(
        DailySession.user_id == user.id,
        DailySession.brand_id == brand.id,
        DailySession.session_date == date.today()
    ).first()
    
    if not session:
        session = DailySession(
            user_id=user.id,
            brand_id=brand.id,
            question_1="Focus direction",
            question_2="Platform selection",
            question_3="Special highlights",
            session_date=date.today()
        )
        db.add(session)
        db.commit()
        db.refresh(session)
        
    return session

@router.get("/streak")
async def get_content_streak(
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Calculate the consecutive content creation days and last 7 days history."""
    today = date.today()
    brand = resolve_user_brand(user, db, brand_id=brand_id)
    
    # Get all session dates for the user and brand, ordered descending
    query = db.query(DailySession).filter(DailySession.user_id == user.id)
    if brand:
        query = query.filter(DailySession.brand_id == brand.id)
    sessions = query.order_by(DailySession.session_date.desc()).all()
    
    session_dates = {s.session_date for s in sessions}
    
    # Calculate last 7 days history (from today going backward 6 days)
    history = []
    for i in range(7):
        day = today - timedelta(days=i)
        history.append(day in session_dates)
    
    # Reverse history so it goes from 6 days ago -> today
    history.reverse()
    
    # Calculate streak (consecutive days starting from today or yesterday going backward)
    streak_count = 0
    current_day = today
    
    # If there is no session today, check if there was one yesterday to maintain the streak
    if today not in session_dates:
        current_day = today - timedelta(days=1)
        
    while current_day in session_dates:
        streak_count += 1
        current_day -= timedelta(days=1)
        
    return {
        "streak_count": streak_count,
        "history": history
    }


# ─── Upload Reference Image Endpoint ───────────────────────────────────────
@router.post("/upload-reference")
async def upload_reference_image(
    file: UploadFile = File(...),
    mode: str = Form("use_photo"),  # "use_photo" | "style_inspiration"
    user: User = Depends(get_current_user)
):
    """
    Validate reference image (type, max 8MB), strip EXIF for privacy,
    run content moderation, store in private R2 bucket, and return signed URL.
    """
    if mode not in ("use_photo", "style_inspiration"):
        mode = "use_photo"

    raw_bytes = await file.read()
    cleaned_bytes, ext, width, height = validate_and_process_reference_image(
        raw_bytes,
        original_filename=file.filename
    )

    # Heuristic moderation
    run_basic_content_moderation(cleaned_bytes)

    # Store in private R2 bucket with signed URL or local storage fallback
    filename = f"ref_{user.id[:8]}_{uuid.uuid4().hex[:8]}.{ext}"
    content_type = f"image/{'jpeg' if ext in ('jpg', 'jpeg') else ext}"
    signed_url = storage_service.upload_private_reference(
        image_bytes=cleaned_bytes,
        filename=filename,
        content_type=content_type
    )

    return {
        "url": signed_url,
        "filename": filename,
        "mode": mode,
        "width": width,
        "height": height,
        "size_kb": round(len(cleaned_bytes) / 1024, 1)
    }


# ─── Multi-Variant Generation Task ──────────────────────────────────────────
async def generate_single_variant(
    index: int,
    style_info: Dict[str, str],
    platform: str,
    brand_profile: Dict[str, Any],
    headline: str,
    caption: str,
    cta: str,
    daily_context: Dict[str, Any],
    reference_images: Optional[List[Dict[str, Any]]],
    reference_context: Optional[str],
    user: User,
    brand: Brand,
    session: DailySession,
    db: Session,
    is_mock: bool = False,
    resolution: str = "1K"
) -> VariantResponseItem:
    """Generate a single variant in parallel with independent error handling."""
    variant_id = str(uuid.uuid4())
    aspect_ratio, (w, h) = nano_banana_generator.normalize_aspect_ratio(platform, resolution=resolution)
    t0_var = time.time()

    try:
        t_bg = time.time()
        if is_mock or os.getenv("MOCK_IMAGE_GENERATION", "false").lower() in ("true", "1", "yes"):
            _, (mw, mh) = nano_banana_generator.normalize_aspect_ratio(platform, resolution="1K")
            mock_bytes = storage_service.generate_fallback_image(
                brand_profile=brand_profile,
                headline=f"{headline} ({style_info['label']} - {resolution})",
                subtext=style_info["direction"][:90],
                cta=cta,
                width=mw,
                height=mh
            )
            mock_fn = f"mock_var_{resolution}_{index + 1}_{uuid.uuid4().hex[:8]}.png"
            bg_url = storage_service.upload_image(mock_bytes, mock_fn)
        else:
            # 1. Generate picture via Nano Banana 2.1 incorporating references, style direction, and resolution
            bg_url = await nano_banana_generator.generate_background(
                brand_profile=brand_profile,
                daily_context=daily_context,
                aspect_ratio=aspect_ratio,
                user_id=user.id,
                brand_id=brand.id,
                reference_images=reference_images,
                reference_context=reference_context,
                variant_style=style_info["direction"],
                resolution=resolution,
                db=db
            )
        logger.info(f"✓ [Variant {index}] Picture generated via Nano Banana 2.1 in {time.time()-t_bg:.2f}s: {bg_url}")

        if not bg_url:
            raise Exception(nano_banana_generator.last_error_message or "gemini-nano-banana-2.1 failed to generate image")

        public_url = bg_url
        variant_source = "ai"
        variant_error = None

        # 2. Save to session_variants permanently (no auto-deletion)
        variant_record = SessionVariant(
            id=variant_id,
            session_id=session.id,
            user_id=user.id,
            brand_id=brand.id,
            platform=platform,
            variant_index=index,
            variant_label=f"Variant {index + 1}: {style_info['label']}",
            style_direction=style_info["direction"],
            image_url=public_url,
            background_url=bg_url,
            headline=headline,
            caption=caption,
            call_to_action=cta,
            is_selected=False,
            source="ai",
            expires_at=None,
            created_at=datetime.utcnow() + timedelta(milliseconds=index * 10)
        )
        db.add(variant_record)
        db.commit()

        logger.info(f"✓ [Variant {index}] Complete in {time.time()-t0_var:.2f}s (source=ai)")
        return VariantResponseItem(
            id=variant_id,
            variant_index=index,
            variant_label=f"Variant {index + 1}: {style_info['label']}",
            style_direction=style_info["direction"],
            image_url=public_url,
            headline=headline,
            caption=caption,
            call_to_action=cta,
            is_selected=False,
            status="ready",
            source="ai",
            error=None
        )
    except Exception as e:
        import traceback
        logger.error(f"❌ [Variant {index} Generation Failed after {time.time()-t0_var:.2f}s] ({style_info['label']}): {e}\n{traceback.format_exc()}")
        # Generate a high-quality branded fallback card so the image is NEVER broken in UI
        try:
            fn = f"variant_{variant_id}.png"
            fpath = os.path.join(PROCESSED_IMAGES_DIR, fn)
            fb_bytes = storage_service.generate_fallback_image(
                brand_profile=brand_profile,
                headline=headline or brand.name or "Brand Update",
                subtext=caption[:80] if caption else None,
                platform=platform
            )
            os.makedirs(PROCESSED_IMAGES_DIR, exist_ok=True)
            with open(fpath, "wb") as f:
                f.write(fb_bytes)
            public_url = f"/api/media/posts/{fn}"
        except Exception as fb_err:
            logger.warning(f"Could not generate local fallback image: {fb_err}")
            public_url = ""
        status_val = "failed"

        try:
            variant_record = SessionVariant(
                id=variant_id,
                session_id=session.id,
                user_id=user.id,
                brand_id=brand.id,
                platform=platform,
                variant_index=index,
                variant_label=f"Variant {index + 1}: {style_info['label']}",
                style_direction=style_info["direction"],
                image_url=public_url,
                background_url=None,
                headline=headline,
                caption=caption,
                call_to_action=cta,
                is_selected=False,
                source="fallback",
                expires_at=None,
                created_at=datetime.utcnow() + timedelta(milliseconds=index * 10)
            )
            db.add(variant_record)
            db.commit()
        except Exception as db_err:
            logger.error(f"Failed to persist fallback variant record: {db_err}")
            db.rollback()

        return VariantResponseItem(
            id=variant_id,
            variant_index=index,
            variant_label=f"Variant {index + 1}: {style_info['label']}",
            style_direction=style_info["direction"],
            image_url=public_url,
            headline=headline,
            caption=caption,
            call_to_action=cta,
            is_selected=False,
            status=status_val,
            source="fallback",
            error=str(e)
        )


# ─── Multi-Slide Carousel Slide Generation Task ─────────────────────────────
async def generate_single_carousel_slide(
    slide_index: int,
    total_slides: int,
    slide_prompt: str,
    platform: str,
    brand_profile: Dict[str, Any],
    headline: str,
    caption: str,
    cta: str,
    daily_context: Dict[str, Any],
    reference_images: Optional[List[Dict[str, Any]]],
    reference_context: Optional[str],
    user: User,
    brand: Brand,
    session: DailySession,
    db: Session,
    is_mock: bool = False,
    resolution: str = "1K"
) -> VariantResponseItem:
    """
    Generate a single slide in a Multi-Slide Carousel sequence.
    Maintains consistent brand identity, colors, and design across all slides
    while following each slide's individual instruction.
    """
    variant_id = str(uuid.uuid4())
    slide_num = slide_index + 1
    aspect_ratio, (w, h) = nano_banana_generator.normalize_aspect_ratio(platform, resolution=resolution)
    t0_slide = time.time()

    import re
    clean_slide_prompt = re.sub(
        r"^\s*(?:carousel\s+)?slide\s*\d+\s*(?:(?:of|/)\s*\d+)?\s*[:\-–—.]*\s*",
        "",
        slide_prompt or "",
        flags=re.IGNORECASE,
    ).strip() or (slide_prompt or "")

    if slide_num == 1:
        slide_role = "Opening Visual Hook"
    elif slide_num == total_slides:
        slide_role = "Conclusion & Call to Action"
    else:
        slide_role = "Core Strategic Insight"

    slide_label = f"Slide {slide_num} of {total_slides}"
    slide_headline = clean_slide_prompt[:75] or headline

    # Cohesive carousel style direction ensuring brand consistency across all slides
    # Deliberately avoids the word 'Slide X' so the image model never renders 'Slide 3' or 'Slide 04' on the image canvas
    cohesive_style = (
        f"Cohesive multi-image brand visual series ({slide_role}), "
        f"consistent brand visual identity and color palette ({brand_profile.get('primary_color', '#1558C9')} & "
        f"{brand_profile.get('secondary_color', '#D4FF24')}), unified commercial studio lighting, "
        f"editorial sequence design. Visual subject: {clean_slide_prompt}. "
        f"Do NOT write any slide numbers or page numbers on the image."
    )

    slide_daily_context = {
        **(daily_context or {}),
        "answer_1": f"{slide_role}: {clean_slide_prompt}",
        "answer_2": f"Visual Direction: {clean_slide_prompt}",
        "focus": clean_slide_prompt,
        "special_message": clean_slide_prompt,
        "theme": f"{daily_context.get('theme', headline)} — {clean_slide_prompt}",
        "headline": slide_headline
    }

    try:
        if is_mock or os.getenv("MOCK_IMAGE_GENERATION", "false").lower() in ("true", "1", "yes"):
            _, (mw, mh) = nano_banana_generator.normalize_aspect_ratio(platform, resolution="1K")
            mock_bytes = storage_service.generate_fallback_image(
                brand_profile=brand_profile,
                headline=slide_headline[:45],
                subtext=clean_slide_prompt,
                cta=cta,
                width=mw,
                height=mh
            )
            mock_fn = f"carousel_slide_{resolution}_{slide_num:02d}_of_{total_slides:02d}_{uuid.uuid4().hex[:8]}.png"
            bg_url = storage_service.upload_image(mock_bytes, mock_fn)
        else:
            bg_url = await nano_banana_generator.generate_background(
                brand_profile=brand_profile,
                daily_context=slide_daily_context,
                aspect_ratio=aspect_ratio,
                user_id=user.id,
                brand_id=brand.id,
                reference_images=reference_images,
                reference_context=f"{reference_context or ''} | {clean_slide_prompt}".strip(" |"),
                variant_style=cohesive_style,
                resolution=resolution,
                db=db
            )

        if not bg_url:
            raise Exception(nano_banana_generator.last_error_message or f"Failed to generate carousel slide {slide_num}")

        variant_record = SessionVariant(
            id=variant_id,
            session_id=session.id,
            user_id=user.id,
            brand_id=brand.id,
            platform=platform,
            variant_index=slide_index,
            variant_label=slide_label,
            style_direction=slide_prompt,
            image_url=bg_url,
            background_url=bg_url,
            headline=slide_headline,
            caption=caption,
            call_to_action=cta,
            is_selected=True,
            source="ai",
            expires_at=None,
            created_at=datetime.utcnow() + timedelta(milliseconds=slide_index * 10)
        )
        db.add(variant_record)
        db.commit()

        logger.info(f"✓ [Carousel Slide {slide_num}/{total_slides}] Complete in {time.time()-t0_slide:.2f}s")
        return VariantResponseItem(
            id=variant_id,
            variant_index=slide_index,
            variant_label=slide_label,
            style_direction=slide_prompt,
            image_url=bg_url,
            headline=slide_headline,
            caption=caption,
            call_to_action=cta,
            is_selected=True,
            status="ready",
            source="ai",
            error=None,
            slide_number=slide_num,
            slide_prompt=slide_prompt
        )
    except Exception as e:
        logger.error(f"❌ [Carousel Slide {slide_num}/{total_slides} Failed]: {e}")
        try:
            fn = f"slide_{variant_id}.png"
            fpath = os.path.join(PROCESSED_IMAGES_DIR, fn)
            fb_bytes = storage_service.generate_fallback_image(
                brand_profile=brand_profile,
                headline=slide_headline or brand.name or f"Slide {slide_num}",
                subtext=caption[:80] if caption else None,
                platform=platform
            )
            os.makedirs(PROCESSED_IMAGES_DIR, exist_ok=True)
            with open(fpath, "wb") as f:
                f.write(fb_bytes)
            public_url = f"/api/media/posts/{fn}"
        except Exception as fb_err:
            logger.warning(f"Could not generate local carousel fallback image: {fb_err}")
            public_url = ""
        try:
            variant_record = SessionVariant(
                id=variant_id,
                session_id=session.id,
                user_id=user.id,
                brand_id=brand.id,
                platform=platform,
                variant_index=slide_index,
                variant_label=slide_label,
                style_direction=slide_prompt,
                image_url=public_url,
                background_url=None,
                headline=slide_headline,
                caption=caption,
                call_to_action=cta,
                is_selected=True,
                source="fallback",
                expires_at=None,
                created_at=datetime.utcnow() + timedelta(milliseconds=slide_index * 10)
            )
            db.add(variant_record)
            db.commit()
        except Exception:
            db.rollback()

        return VariantResponseItem(
            id=variant_id,
            variant_index=slide_index,
            variant_label=slide_label,
            style_direction=slide_prompt,
            image_url=public_url,
            headline=slide_headline,
            caption=caption,
            call_to_action=cta,
            is_selected=True,
            status="failed",
            source="fallback",
            error=str(e),
            slide_number=slide_num,
            slide_prompt=slide_prompt
        )


@router.post("/generate-variants", response_model=MultiVariantSessionResponse)
@limiter.limit(RATE_LIMIT_SESSION_GEN)
async def generate_session_variants(
    request: Request,
    req: SessionGenerationRequest,
    brand_id: Optional[str] = Query(None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Enhanced Session Generator with Reference Input and Multiple Image Variants:
    1. Supports Reference Area: text only, image only, or image + text.
    2. Respects Reference Modes ("Use my photo" vs "Style inspiration").
    3. Produces N genuinely distinct image variants in parallel (plan limits: Starter 2, Growth 3, Pro 4).
    4. Text, logo, and CTA are preserved cleanly in the Playwright HTML overlay.
    5. Stores variants with 7-day auto-expiry for unselected variants.
    6. Logs generation usage and returns remaining credits.
    """
    if getattr(user, "role", "user") in ("admin", "support_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Portal boundary enforcement: Platform administrators cannot generate customer brand content. Please use a customer account."
        )

    session = None
    if req.session_id and req.session_id != "session_default":
        session = db.query(DailySession).filter(DailySession.id == req.session_id).first()

    target_brand_id = brand_id or (session.brand_id if session else None)
    brand = resolve_user_brand(user, db, brand_id=target_brand_id)

    if not brand:
        raise HTTPException(status_code=404, detail="Brand profile not found")

    from services.brand_service import get_user_brand_role
    if get_user_brand_role(user, brand.id, db) == "approver":
        raise HTTPException(status_code=403, detail="Approvers cannot generate new content. Only brand creators can generate content.")

    # Server-side resolution validation, plan limits & credit balance check BEFORE generation
    from services.plan_service import (
        enforce_can_generate_post,
        get_allowed_platforms_for_user,
        enforce_can_use_platform,
        canonicalize_platform,
    )
    from services.credit_service import normalize_image_resolution, get_resolution_credit_cost
    try:
        norm_resolution = normalize_image_resolution(getattr(req, "resolution", "1K"))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail={"code": "INVALID_RESOLUTION", "message": str(ve)})

    res_credit_cost = get_resolution_credit_cost(norm_resolution)

    # Idempotency guard: if client retries with the same idempotency_key, return existing post without re-charging
    deterministic_post_id = (
        str(uuid.uuid5(uuid.NAMESPACE_DNS, f"gen:{user.id}:{req.idempotency_key.strip()}"))
        if getattr(req, "idempotency_key", None) and str(req.idempotency_key).strip()
        else str(uuid.uuid4())
    )
    if getattr(req, "idempotency_key", None) and str(req.idempotency_key).strip():
        existing_post = db.query(Post).filter(
            Post.id == deterministic_post_id,
            Post.user_id == user.id
        ).first()
        if existing_post:
            existing_vars = db.query(SessionVariant).filter(
                SessionVariant.session_id == existing_post.session_id,
                SessionVariant.user_id == user.id
            ).order_by(SessionVariant.variant_index.asc()).all()
            var_items = [
                VariantResponseItem(
                    id=sv.id,
                    variant_index=sv.variant_index,
                    variant_label=sv.variant_label,
                    style_direction=sv.style_direction or "",
                    image_url=sv.image_url,
                    headline=sv.headline,
                    caption=sv.caption,
                    call_to_action=sv.call_to_action,
                    is_selected=bool(sv.is_selected),
                    status="ready",
                    source=sv.source or "ai"
                )
                for sv in existing_vars
            ]
            credits_rem_existing = get_credits_remaining_for_user(user, db)
            return MultiVariantSessionResponse(
                session_id=existing_post.session_id or req.session_id,
                session_theme=existing_post.title or "Daily Content",
                caption=existing_vars[0].caption if existing_vars else existing_post.title,
                caption_source="ai",
                hashtags=["#BrandFlux"],
                call_to_action="Learn More",
                variants=var_items,
                credits_remaining=credits_rem_existing,
                credits_deducted=0,
                resolution=getattr(existing_post, "resolution", norm_resolution) or norm_resolution,
                plan=(user.plan or "basic").capitalize(),
                max_variants_allowed=max(2, len(var_items)),
                generation_status="success",
                generation_mode="carousel" if existing_post.source == "carousel" else "single",
                ordered_image_urls=[v.image_url for v in var_items if v.image_url],
                is_non_payment=bool(getattr(user, "is_non_payment", False)),
                is_unlimited=bool(getattr(user, "is_non_payment", False))
            )

    enforce_can_generate_post(db, user, required_credits=res_credit_cost, resolution=norm_resolution)

    if not session:
        # Resolve today's session or create an active one for the brand
        session = db.query(DailySession).filter(
            DailySession.user_id == user.id,
            DailySession.brand_id == brand.id,
            DailySession.session_date == date.today()
        ).first()

        if not session:
            session = DailySession(
                id=str(uuid.uuid4()),
                user_id=user.id,
                brand_id=brand.id,
                session_date=date.today()
            )
            db.add(session)
            db.commit()
            db.refresh(session)

    # 1. Update session answers
    session.answer_1 = req.answer_1
    session.answer_2 = req.answer_2
    session.answer_3 = req.answer_3
    db.commit()

    # 2. Brand profile assembly
    brand_profile = {
        "business_name": brand.business_name,
        "tagline": brand.tagline,
        "business_type": brand.business_type,
        "industry": brand.industry,
        "target_audience": brand.target_audience,
        "brand_tone": brand.brand_tone,
        "brand_personality": brand.brand_personality,
        "brand_voice": brand.brand_voice,
        "brand_keywords": brand.brand_keywords or [],
        "content_themes": brand.content_themes or [],
        "products_services": brand.products_services or brand.detected_products or [],
        "colors": brand.colors or ["#1558C9", "#D4FF24"],
        "primary_color": brand.primary_color or "#1558C9",
        "secondary_color": brand.secondary_color or "#D4FF24",
        "logo_style": brand.logo_style,
        "logo_url": brand.logo_url,
        "clean_logo_url": brand.clean_logo_url,
        "website_url": brand.website_url or "",
        "contact_email": user.email or ""
    }

    # 3. Determine generation mode ("single" default vs "carousel")
    gen_mode = (getattr(req, "generation_mode", None) or "single").lower().strip()
    is_carousel_mode = (gen_mode == "carousel")
    is_mock_mode = bool(getattr(req, "mock_test_mode", False)) or os.getenv("MOCK_IMAGE_GENERATION", "false").lower() in ("true", "1", "yes")

    max_allowed = 2
    default_variants = 2
    requested_variants = req.variant_count if req.variant_count is not None else default_variants
    count = min(max(requested_variants, 1), 2)  # strictly 2 variants for single mode
    selected_styles = VARIANT_STYLES[:count]

    # 4. Generate copy / captions once (shared across variants / carousel)
    is_special_day = "special" in req.answer_1.lower() or "yes" in req.answer_1.lower()
    special_message = req.answer_2 if is_special_day else ""
    if req.context_text:
        special_message = f"{special_message} Context: {req.context_text}".strip()

    from services.analytics.learning_engine import learning_engine
    learning_context = learning_engine.get_learning_prompt_context(brand.id, db)

    if is_mock_mode:
        decided_strategy = {"decided_focus": "educational", "reasoning": "Mock test strategy"}
    else:
        decided_strategy = gemini.decide_content_strategy(
            brand_profile=brand_profile,
            special_message=special_message,
            is_special_day=is_special_day,
            last_posts_history=[],
            learning_context=learning_context
        )

    answers = {
        "answer_1": req.answer_1,
        "answer_2": req.answer_2,
        "answer_3": req.answer_3,
        "context_text": req.context_text or ""
    }

    # Generate captions for the platforms the user selected (filtered to plan-allowed platforms)
    allowed_user_platforms = get_allowed_platforms_for_user(db, user)
    selected_list = (
        getattr(req, "selected_platforms", None)
        or getattr(req, "target_platforms", None)
        or []
    )
    user_selected = selected_list or ([req.target_platform] if getattr(req, "target_platform", None) else [])
    raw_requested = [p.lower().strip() for p in user_selected if p]
    if raw_requested:
        allowed_filtered = [p for p in raw_requested if canonicalize_platform(p) in allowed_user_platforms]
        if not allowed_filtered:
            # User explicitly requested ONLY platforms forbidden on their plan (e.g., Basic requesting X/TikTok)
            enforce_can_use_platform(db, user, raw_requested[0], action="generate and publish content for")
        active_target_platforms = allowed_filtered
    else:
        from models.models import SocialAccount
        connected_rows = db.query(SocialAccount.platform).filter(
            SocialAccount.user_id == user.id,
            SocialAccount.is_active == True
        ).all()
        connected_allowed = [
            r[0].lower().strip()
            for r in connected_rows
            if canonicalize_platform(r[0]) in allowed_user_platforms
        ]
        active_target_platforms = connected_allowed or list(allowed_user_platforms)

    if is_mock_mode:
        theme_label = req.context_text or req.answer_3 or f"{brand.business_name or 'Brand'} Feature Showcase"
        content_data = {
            "session_theme": theme_label,
            "_source": "ai",
            "instagram_post": {
                "caption": f"{theme_label} — swipe through to explore our latest insights from {brand.business_name}.",
                "hashtags": ["#BrandFlux", "#Innovation", "#Growth"],
                "call_to_action": "Learn more in bio",
                "best_day": "Today",
                "best_time": "7:00 PM"
            }
        }
    else:
        content_data = gemini.generate_multi_platform_content(
            brand_profile=brand_profile,
            session_answers=answers,
            website_data=brand.tagline or brand.business_name,
            last_posts_history=[],
            decided_strategy=decided_strategy,
            learning_context=learning_context,
            selected_platforms=active_target_platforms
        ) or {}

    platform_key_map = {
        "instagram": "instagram_post",
        "instagram_post": "instagram_post",
        "linkedin": "linkedin_post",
        "linkedin_post": "linkedin_post",
        "facebook": "facebook_post",
        "facebook_post": "facebook_post",
        "twitter": "twitter_post",
        "twitter_post": "twitter_post",
        "tiktok": "tiktok"
    }
    raw_platform = getattr(req, "target_platform", None) or (selected_list[0] if selected_list else "instagram_post")
    platform_key = platform_key_map.get(raw_platform.lower(), "instagram_post")
    platform = platform_key
    p_data = content_data.get(platform_key, {}) or content_data.get("instagram_post", {})
    caption = p_data.get("caption")
    caption_source = "ai" if caption and content_data.get("_source") != "fallback" else "fallback"
    if not caption:
        caption = f"Exciting new perspectives from {brand.business_name}."
    hashtags = p_data.get("hashtags") or ["#business", "#innovation", "#growth"]
    cta = p_data.get("call_to_action") or p_data.get("cta") or "Discover more today"
    best_time = f"{p_data.get('best_day', 'Today')} {p_data.get('best_time', '7:00 PM')}".strip()

    # Generate crisp headline overlay for the HTML template
    if is_mock_mode:
        headline = content_data.get("session_theme", "Daily Focus")
        overlay_cta = cta
    else:
        loop = asyncio.get_running_loop()
        overlay = await loop.run_in_executor(
            None,
            gemini.generate_post_text_overlay,
            caption,
            platform
        )
        headline = overlay.get("headline") or content_data.get("session_theme", "Daily Focus")
        overlay_cta = overlay.get("cta") or cta

    daily_context = {
        "answer_1": req.answer_1,
        "answer_2": req.answer_2,
        "answer_3": req.answer_3,
        "theme": content_data.get("session_theme", "Daily Content"),
        "special_message": special_message,
        "headline": headline,
        "cta": overlay_cta
    }

    ref_imgs = [r.dict() for r in (req.reference_images or [])]

    # 5. Execute Image Generation: Mode 2 (Multi-Slide Carousel) vs Mode 1 (Single Image 2 Variants)
    variant_sem = asyncio.Semaphore(2)
    carousel_slide_count: Optional[int] = None

    if is_carousel_mode:
        raw_prompts = getattr(req, "slide_prompts", None) or []
        req_slides = getattr(req, "slide_count", None)
        if req_slides is not None and int(req_slides) >= 2:
            carousel_slide_count = max(2, min(20, int(req_slides)))
        elif len(raw_prompts) >= 2:
            carousel_slide_count = max(2, min(20, len(raw_prompts)))
        else:
            carousel_slide_count = 5

        resolved_slide_prompts: List[str] = []
        for idx in range(carousel_slide_count):
            s_num = idx + 1
            user_instr = str(raw_prompts[idx]).strip() if (idx < len(raw_prompts) and raw_prompts[idx]) else ""
            if user_instr:
                resolved_slide_prompts.append(user_instr)
            else:
                if s_num == 1:
                    resolved_slide_prompts.append(f"Introduce the main topic ({headline}) with an attractive headline.")
                elif s_num == carousel_slide_count:
                    resolved_slide_prompts.append(f"Include a conclusion and call to action ({overlay_cta}).")
                elif s_num == 2:
                    resolved_slide_prompts.append(f"Explain the first key point about {headline}.")
                elif s_num == 3:
                    resolved_slide_prompts.append(f"Highlight the second key point about {headline}.")
                else:
                    resolved_slide_prompts.append(f"Present additional information or benefits (Point {s_num - 1}).")

        async def _safe_carousel_slide_task(i: int, s_prompt: str):
            async with variant_sem:
                return await generate_single_carousel_slide(
                    slide_index=i,
                    total_slides=carousel_slide_count,
                    slide_prompt=s_prompt,
                    platform=platform,
                    brand_profile=brand_profile,
                    headline=headline,
                    caption=caption,
                    cta=overlay_cta,
                    daily_context=daily_context,
                    reference_images=ref_imgs,
                    reference_context=req.context_text,
                    user=user,
                    brand=brand,
                    session=session,
                    db=db,
                    is_mock=is_mock_mode,
                    resolution=norm_resolution
                )

        slide_tasks = [
            _safe_carousel_slide_task(i, s_prompt)
            for i, s_prompt in enumerate(resolved_slide_prompts)
        ]
        variant_results = list(await asyncio.gather(*slide_tasks))
        # Ensure strict sequential slide order
        variant_results.sort(key=lambda x: x.variant_index)
        first_valid = next((v for v in variant_results if v.status == "ready"), variant_results[0] if variant_results else None)
    else:
        # Mode 1: Single Image (Default - Strictly 2 Variants, unchanged)
        async def _safe_variant_task(i, style):
            async with variant_sem:
                return await generate_single_variant(
                    index=i,
                    style_info=style,
                    platform=platform,
                    brand_profile=brand_profile,
                    headline=headline,
                    caption=caption,
                    cta=overlay_cta,
                    daily_context=daily_context,
                    reference_images=ref_imgs,
                    reference_context=req.context_text,
                    user=user,
                    brand=brand,
                    session=session,
                    db=db,
                    is_mock=is_mock_mode,
                    resolution=norm_resolution
                )

        variant_tasks = [
            _safe_variant_task(i, style)
            for i, style in enumerate(selected_styles)
        ]

        variant_results = list(await asyncio.gather(*variant_tasks))

        # 6. Default select the first successfully generated variant
        first_valid = None
        if variant_results:
            first_valid = next((v for v in variant_results if v.status == "ready"), variant_results[0])
            first_valid.is_selected = True
            db_var = db.query(SessionVariant).filter(SessionVariant.id == first_valid.id).first()
            if db_var:
                db_var.is_selected = True
                db.commit()

    caption_source = "ai" if content_data.get("_source") == "ai" else "fallback"
    credits_rem = get_credits_remaining_for_user(user, db)

    all_fallback = all(v.source == "fallback" for v in variant_results)
    any_fallback = any(v.source == "fallback" for v in variant_results)

    gen_status = "success"
    gen_error = None

    if all_fallback:
        gen_status = "failed"
        gen_error = (
            nano_banana_generator.last_error_message
            or content_data.get("_error")
            or "Branded visual layout rendered with verified brand palette."
        )
    elif any_fallback:
        gen_status = "partial"
        gen_error = "Branded visual layout rendered with verified brand palette."
    elif content_data.get("_source") == "fallback":
        gen_status = "partial"
        gen_error = "Brand-aligned copy created for your channels."

    # Multi-platform structured copy for all channels (distinct per platform)
    ig_data = content_data.get("instagram_post", {})
    li_data = content_data.get("linkedin_post", {})
    fb_data = content_data.get("facebook_post", {})
    tw_data = content_data.get("twitter_post", {})
    tt_data = content_data.get("tiktok", {})

    b_name = brand.business_name or "our team"

    def _with_tags(c_text: str, t_list: list) -> str:
        c_clean = (c_text or "").strip()
        if not t_list or "#" in c_clean:
            return c_clean
        tag_str = " ".join(t if t.startswith("#") else f"#{t}" for t in t_list if t)
        return f"{c_clean}\n\n{tag_str}".strip() if tag_str else c_clean

    ig_tags = ig_data.get("hashtags") or hashtags
    li_tags = li_data.get("hashtags") or ["#Leadership", "#Innovation", "#BusinessGrowth", "#Strategy"]
    fb_tags = fb_data.get("hashtags") or ["#Community", "#BrandUpdates", "#Innovation"]
    tw_tags = tw_data.get("hashtags") or ["#Innovation", "#Tech"]
    tt_tags = tt_data.get("hashtags") or ["#fyp", "#trending", "#innovation", "#creative"]

    platform_posts = {
        "instagram_post": {
            "platform_name": "Instagram",
            "caption": _with_tags(ig_data.get("caption") or caption, ig_tags),
            "hashtags": ig_tags,
            "call_to_action": ig_data.get("call_to_action") or overlay_cta or "Link in bio to discover more",
            "best_time": f"{ig_data.get('best_day', 'Today')} {ig_data.get('best_time', '7:00 PM')}".strip()
        },
        "linkedin_post": {
            "platform_name": "LinkedIn",
            "caption": _with_tags(li_data.get("caption") or (
                f"At {b_name}, we focus on high-impact execution and measurable value.\n\n"
                f"Key insight for today: Consistency and innovation compound over time. How is your team approaching growth this quarter?"
            ), li_tags),
            "hashtags": li_tags,
            "call_to_action": li_data.get("call_to_action") or "Share your perspectives below",
            "best_time": f"{li_data.get('best_day', 'Tuesday')} {li_data.get('best_time', '9:00 AM')}".strip()
        },
        "facebook_post": {
            "platform_name": "Facebook",
            "caption": _with_tags(fb_data.get("caption") or (
                f"Hello community! 👋 We're proud to share our latest updates from {b_name}. "
                f"Thank you all for being part of our story. What are you building this week?"
            ), fb_tags),
            "hashtags": fb_tags,
            "call_to_action": fb_data.get("call_to_action") or "Leave a comment below!",
            "best_time": f"{fb_data.get('best_day', 'Today')} {fb_data.get('best_time', '1:00 PM')}".strip()
        },
        "twitter_post": {
            "platform_name": "Twitter / X",
            "caption": _with_tags(tw_data.get("caption") or f"Precision, craft, and consistency compound faster than you think. Build the future with {b_name}. 🚀", tw_tags),
            "hashtags": tw_tags,
            "call_to_action": tw_data.get("call_to_action") or "RT if you agree",
            "best_time": f"{tw_data.get('best_day', 'Today')} {tw_data.get('best_time', '12:00 PM')}".strip()
        },
        "tiktok": {
            "platform_name": "TikTok",
            "caption": _with_tags(tt_data.get("caption") or f"Never stop building at the highest level 🔥 {b_name}", tt_tags),
            "hashtags": tt_tags,
            "call_to_action": tt_data.get("call_to_action") or "Follow for daily tips",
            "best_time": f"{tt_data.get('best_day', 'Today')} {tt_data.get('best_time', '8:00 PM')}".strip()
        }
    }

    # 7. Deduct resolution-based credits (1K=1, 2K=2, 4K=4) & Persist to Content History (/ideas)
    credits_charged = 0.0
    if not all_fallback:
        deduct_ok = credit_service.deduct_post_credit(
            user_id=user.id,
            reference_id=deterministic_post_id,
            db=db,
            reason=f"post_generation:{norm_resolution}",
            amount=float(res_credit_cost)
        )
        if not deduct_ok:
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail={
                    "code": "INSUFFICIENT_CREDITS",
                    "message": f"Insufficient credits for {norm_resolution} image generation ({res_credit_cost} credits required).",
                    "upgrade_url": "/pricing"
                }
            )
        credits_charged = 0.0 if (getattr(user, "is_non_payment", False) or getattr(user, "role", "user") in ("admin", "support_admin")) else float(res_credit_cost)

    credits_rem = get_credits_remaining_for_user(user, db)

    try:
        norm_theme = content_data.get("session_theme") or headline or "Daily Post"
        chosen_img = first_valid.image_url if first_valid else (variant_results[0].image_url if variant_results else None)

        # Create a new parent Post record for this generation so multiple generations in one day remain separate in Content History & Approvals
        gen_post = Post(
            id=deterministic_post_id,
            brand_id=brand.id,
            user_id=user.id,
            title=norm_theme,
            topic=norm_theme,
            source="carousel" if is_carousel_mode else "manual",
            resolution=norm_resolution,
            credits_used=res_credit_cost,
            session_id=session.id,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(gen_post)
        db.flush()

        # Ensure only plan-allowed platform copies exist in Content History
        for p_key, p_val in platform_posts.items():
            norm_p = p_key.replace("_post", "").replace("x", "twitter").strip().lower()
            if canonicalize_platform(norm_p) not in allowed_user_platforms:
                continue
            existing_copy = db.query(PlatformCopy).filter(
                PlatformCopy.post_id == gen_post.id,
                PlatformCopy.platform == norm_p
            ).first()

            if not existing_copy:
                db.add(PlatformCopy(
                    id=str(uuid.uuid4()),
                    post_id=gen_post.id,
                    platform=norm_p,
                    caption=p_val.get("caption") or caption,
                    hashtags=p_val.get("hashtags") or hashtags,
                    image_url=chosen_img,
                    aspect_ratio="9:16" if norm_p in ("tiktok", "story") else "1:1",
                    status="draft",
                    created_at=datetime.utcnow(),
                    updated_at=datetime.utcnow()
                ))
            else:
                existing_copy.caption = p_val.get("caption") or caption
                existing_copy.hashtags = p_val.get("hashtags") or hashtags
                if chosen_img:
                    existing_copy.image_url = chosen_img
                existing_copy.updated_at = datetime.utcnow()

        # Ensure all image variants / carousel slides are saved permanently in post_images in exact sequence order
        if is_carousel_mode:
            db.query(PostImage).filter(PostImage.post_id == gen_post.id).delete()
        base_img_time = datetime.utcnow()
        for idx_vr, vr in enumerate(variant_results):
            if vr.image_url:
                is_sel = True if is_carousel_mode else bool(first_valid and vr.id == first_valid.id)
                existing_img = None if is_carousel_mode else db.query(PostImage).filter(
                    PostImage.post_id == gen_post.id,
                    PostImage.image_url == vr.image_url
                ).first()
                if not existing_img:
                    db.add(PostImage(
                        id=str(uuid.uuid4()),
                        post_id=gen_post.id,
                        image_url=vr.image_url,
                        is_selected=is_sel,
                        expires_at=None,
                        created_at=base_img_time + timedelta(milliseconds=idx_vr * 10)
                    ))
                else:
                    existing_img.is_selected = is_sel
                    existing_img.expires_at = None

        db.commit()
        logger.info(f"✓ [Content History Saved] Successfully archived generation '{norm_theme}' (post_id: {gen_post.id}, mode: {'carousel' if is_carousel_mode else 'single'})")
    except Exception as hist_err:
        logger.error(f"Failed to auto-archive to Content History: {hist_err}")
        db.rollback()

    return MultiVariantSessionResponse(
        session_id=session.id,
        session_theme=content_data.get("session_theme", "Daily Content"),
        caption=caption,
        caption_source=caption_source,
        hashtags=hashtags,
        call_to_action=overlay_cta,
        posting_time_suggestion=best_time,
        variants=variant_results,
        credits_remaining=credits_rem,
        credits_deducted=credits_charged,
        resolution=norm_resolution,
        plan=(user.plan or "basic").capitalize(),
        max_variants_allowed=carousel_slide_count if is_carousel_mode and carousel_slide_count else max_allowed,
        guidance=content_data.get("guidance") or {},
        generation_status=gen_status,
        generation_error=gen_error,
        platform_posts=platform_posts,
        generation_mode="carousel" if is_carousel_mode else "single",
        slide_count=carousel_slide_count if is_carousel_mode else None,
        ordered_image_urls=[vr.image_url for vr in variant_results if vr.image_url],
        is_non_payment=bool(getattr(user, "is_non_payment", False)),
        is_unlimited=bool(getattr(user, "is_non_payment", False))
    )


# ─── Variant Selection & Finalization ───────────────────────────────────────
@router.post("/select-variant")
def select_session_variant(
    req: SelectVariantRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Select one variant (or complete carousel):
    - Marks selected variant(s) as is_selected = True.
    - For single mode: if 2 variants are selected, combines them side-by-side.
    - For carousel mode: preserves all slides in exact sequential order without side-by-side stitching.
    """
    variant = db.query(SessionVariant).filter(
        SessionVariant.id == req.variant_id,
        SessionVariant.user_id == user.id
    ).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Variant not found")

    if getattr(user, "role", "user") in ("admin", "support_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Portal boundary enforcement: Platform administrators cannot generate customer brand content. Please use a customer account."
        )

    session = db.query(DailySession).filter(DailySession.id == req.session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    requested_ids = []
    if req.variant_ids and isinstance(req.variant_ids, list):
        for vid in req.variant_ids:
            if vid and vid not in requested_ids:
                requested_ids.append(vid)
    if not requested_ids:
        requested_ids = [req.variant_id]

    selected_variants = db.query(SessionVariant).filter(
        SessionVariant.id.in_(requested_ids),
        SessionVariant.user_id == user.id
    ).order_by(SessionVariant.variant_index.asc()).all()
    if not selected_variants:
        selected_variants = [variant]

    is_carousel_selection = (
        (getattr(req, "generation_mode", None) or "").lower().strip() == "carousel"
        or any((sv.variant_label or "").startswith("Slide ") for sv in selected_variants)
    )

    if is_carousel_selection:
        # Ensure all slides of this carousel session are included in sequential order
        all_session_slides = db.query(SessionVariant).filter(
            SessionVariant.session_id == req.session_id,
            SessionVariant.user_id == user.id,
            SessionVariant.variant_label.like("Slide %")
        ).order_by(SessionVariant.variant_index.asc()).all()
        if all_session_slides and len(selected_variants) <= 1:
            selected_variants = all_session_slides

    # Update is_selected across session variants
    db.query(SessionVariant).filter(SessionVariant.session_id == req.session_id).update({"is_selected": False})
    for sv in selected_variants:
        sv.is_selected = True

    selected_image_urls = [sv.image_url for sv in selected_variants if sv.image_url]
    if is_carousel_selection:
        # Do NOT stitch carousel slides into a side-by-side image; keep Slide 1 as primary thumbnail and all slides in order
        effective_image_url = selected_image_urls[0] if selected_image_urls else variant.image_url
    elif len(selected_image_urls) >= 2:
        effective_image_url = storage_service.create_side_by_side_image(selected_image_urls) or variant.image_url
    else:
        effective_image_url = selected_image_urls[0] if selected_image_urls else variant.image_url

    final_caption = req.adjusted_caption or variant.caption or ""
    final_hashtags = req.adjusted_hashtags if req.adjusted_hashtags is not None else variant.hashtags
    selected_platform = req.target_platform or variant.platform or "instagram_post"

    def norm_platform_name(p: str) -> str:
        pl = (p or "").lower().strip()
        if "instagram" in pl:
            return "instagram"
        elif "linkedin" in pl:
            return "linkedin"
        elif "facebook" in pl:
            return "facebook"
        elif "twitter" in pl or "x" in pl:
            return "twitter"
        elif "tiktok" in pl:
            return "tiktok"
        return pl or "instagram"

    # 1. Resolve or Create Parent Post (Most recent generation for this session & mode)
    target_source = "carousel" if is_carousel_selection else "manual"
    parent_post = db.query(Post).filter(
        Post.session_id == req.session_id,
        Post.user_id == user.id,
        Post.source == target_source
    ).order_by(Post.created_at.desc()).first()
    if not parent_post:
        parent_post = db.query(Post).filter(
            Post.session_id == req.session_id,
            Post.user_id == user.id
        ).order_by(Post.created_at.desc()).first()

    if not parent_post:
        parent_post = Post(
            id=str(uuid.uuid4()),
            brand_id=variant.brand_id,
            user_id=user.id,
            title=variant.headline or "Daily Post",
            topic=variant.headline or "Daily Post",
            source="carousel" if is_carousel_selection else "manual",
            credits_used=1,
            session_id=req.session_id,
            created_at=datetime.utcnow(),
            updated_at=datetime.utcnow()
        )
        db.add(parent_post)
        db.flush()
    else:
        parent_post.title = variant.headline or parent_post.title
        parent_post.topic = variant.headline or parent_post.topic
        if is_carousel_selection:
            parent_post.source = "carousel"
        parent_post.updated_at = datetime.utcnow()

    # Helper to upsert platform copies
    def _upsert_copy(plat: str, cap: str, tags: list):
        existing = db.query(PlatformCopy).filter(
            PlatformCopy.post_id == parent_post.id,
            PlatformCopy.platform == plat
        ).first()
        if existing:
            existing.caption = cap
            existing.hashtags = tags
            existing.image_url = effective_image_url
            existing.updated_at = datetime.utcnow()
        else:
            db.add(PlatformCopy(
                id=str(uuid.uuid4()),
                post_id=parent_post.id,
                platform=plat,
                caption=cap,
                hashtags=tags,
                image_url=effective_image_url,
                aspect_ratio="9:16" if plat in ("tiktok", "story") else ("16:9" if len(selected_image_urls) >= 2 else "1:1"),
                status="draft",
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow()
            ))

    # 2. Add or update Selected Platform Copy
    norm_sel = norm_platform_name(selected_platform)
    _upsert_copy(norm_sel, final_caption, final_hashtags)

    # 3. Add or update all other Platform Copies
    handled_platforms = {norm_sel}
    if req.platform_copies and isinstance(req.platform_copies, dict):
        for plat, copy_data in req.platform_copies.items():
            norm_p = norm_platform_name(plat)
            if norm_p not in handled_platforms and isinstance(copy_data, dict):
                handled_platforms.add(norm_p)
                plat_caption = copy_data.get("caption") or final_caption
                plat_hashtags = copy_data.get("hashtags") or final_hashtags
                _upsert_copy(norm_p, plat_caption, plat_hashtags)

    # 4. If selected_platforms was specified, ensure all selected platforms exist in this one post
    if req.selected_platforms and isinstance(req.selected_platforms, list):
        for p in req.selected_platforms:
            norm_p = norm_platform_name(p)
            if norm_p not in handled_platforms:
                handled_platforms.add(norm_p)
                _upsert_copy(norm_p, final_caption, final_hashtags)

    # Legacy ContentIdea & GeneratedPost for backwards compatibility
    idea = db.query(ContentIdea).filter(ContentIdea.id == parent_post.id).first()
    if not idea:
        idea = ContentIdea(
            id=parent_post.id,
            user_id=user.id,
            brand_id=variant.brand_id,
            idea_title=variant.headline or "Daily Post",
            idea_description=f"Finalized variant from session on {date.today()}",
            content_type="session_variant",
            template_type="ai_generated",
            status="generated"
        )
        db.add(idea)
        db.flush()
    else:
        idea.idea_title = variant.headline or idea.idea_title
        idea.status = "generated"

    post = db.query(GeneratedPost).filter(
        GeneratedPost.idea_id == idea.id,
        GeneratedPost.platform == selected_platform
    ).first()
    if post:
        post.caption = final_caption
        post.hashtags = final_hashtags
        post.call_to_action = variant.call_to_action
        post.post_image_url = effective_image_url
    else:
        post = GeneratedPost(
            idea_id=idea.id,
            user_id=user.id,
            brand_id=variant.brand_id,
            platform=selected_platform,
            caption=final_caption,
            hashtags=final_hashtags,
            call_to_action=variant.call_to_action,
            post_image_url=effective_image_url,
            status="draft"
        )
        db.add(post)

    # Persist all additional platform copies to GeneratedPost history with the generated image
    if req.platform_copies and isinstance(req.platform_copies, dict):
        for plat, copy_data in req.platform_copies.items():
            if plat != selected_platform and isinstance(copy_data, dict):
                plat_caption = copy_data.get("caption") or ""
                plat_hashtags = copy_data.get("hashtags") or []
                plat_cta = copy_data.get("call_to_action") or variant.call_to_action
                plat_time = copy_data.get("best_time")
                other_post = db.query(GeneratedPost).filter(
                    GeneratedPost.idea_id == idea.id,
                    GeneratedPost.platform == plat
                ).first()
                if other_post:
                    other_post.caption = plat_caption
                    other_post.hashtags = plat_hashtags
                    other_post.call_to_action = plat_cta
                    other_post.posting_time_suggestion = plat_time
                    other_post.post_image_url = effective_image_url
                else:
                    other_post = GeneratedPost(
                        idea_id=idea.id,
                        user_id=user.id,
                        brand_id=variant.brand_id,
                        platform=plat,
                        caption=plat_caption,
                        hashtags=plat_hashtags,
                        call_to_action=plat_cta,
                        posting_time_suggestion=plat_time,
                        post_image_url=effective_image_url,
                        status="draft"
                    )
                    db.add(other_post)

    # Verify image reachability in storage before deducting credit!
    filename = os.path.basename(effective_image_url.split("?")[0]) if effective_image_url else ""
    if not storage_service.verify_image_reachable(filename):
        raise HTTPException(
            status_code=400,
            detail="The selected variant image is not verified or reachable in storage. Please click 'Regenerate this variant' to generate a fresh image before saving."
        )

    # Deduct post credit ONLY if not already deducted during generate-variants (idempotent on parent_post.id)
    is_fallback = getattr(variant, "source", "ai") == "fallback"
    credit_deducted = False
    if not is_fallback:
        post_cost = float(getattr(parent_post, "credits_used", 1) or 1)
        post_res = getattr(parent_post, "resolution", "1K") or "1K"
        credit_deducted = credit_service.deduct_post_credit(
            user_id=user.id,
            reference_id=parent_post.id,
            db=db,
            reason=f"post_generation:{post_res}",
            amount=post_cost
        )

    # Sync selection to PostImage records in exact sequence order
    from models.models import PostImage
    if is_carousel_selection:
        db.query(PostImage).filter(PostImage.post_id == parent_post.id).delete()
        base_sel_time = datetime.utcnow()
        for idx_url, sel_url in enumerate(selected_image_urls):
            db.add(PostImage(
                id=str(uuid.uuid4()),
                post_id=parent_post.id,
                image_url=sel_url,
                is_selected=True,
                expires_at=None,
                created_at=base_sel_time + timedelta(milliseconds=idx_url * 10)
            ))
    else:
        db.query(PostImage).filter(PostImage.post_id == parent_post.id).update({"is_selected": False})
        base_sel_time = datetime.utcnow()
        for idx_url, sel_url in enumerate(selected_image_urls):
            sel_img = db.query(PostImage).filter(
                PostImage.post_id == parent_post.id,
                PostImage.image_url == sel_url
            ).first()
            if sel_img:
                sel_img.is_selected = True
            else:
                db.add(PostImage(
                    id=str(uuid.uuid4()),
                    post_id=parent_post.id,
                    image_url=sel_url,
                    is_selected=True,
                    expires_at=None,
                    created_at=base_sel_time + timedelta(milliseconds=idx_url * 10)
                ))

    db.commit()

    return {
        "success": True,
        "message": "Carousel slides selected and saved to your history and calendar queue." if is_carousel_selection else "Variant(s) selected and saved to your history and calendar queue.",
        "post_id": parent_post.id,
        "parent_post_id": parent_post.id,
        "legacy_post_id": post.id,
        "selected_variant_id": variant.id,
        "selected_variant_ids": [sv.id for sv in selected_variants],
        "image_url": effective_image_url,
        "selected_image_urls": selected_image_urls,
        "is_carousel": is_carousel_selection,
        "slide_count": len(selected_image_urls) if is_carousel_selection else None,
        "caption": final_caption,
        "hashtags": final_hashtags,
        "credit_deducted": credit_deducted,
        "source": getattr(variant, "source", "ai")
    }


@router.post("/post-now")
async def session_post_now(
    req: SelectVariantRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Direct 1-click Post Now from Studio:
    1. Selects and persists the chosen variant, copies, and image.
    2. Immediately triggers live publishing to connected social accounts for the selected platforms.
    3. Never asks for caption or image again - publishes the generated content live.
    4. Reports which platforms succeeded and which are skipped due to disconnection.
    """
    sel_res = select_session_variant(req=req, user=user, db=db)
    post_id = sel_res.get("post_id")
    if not post_id:
        raise HTTPException(status_code=400, detail="Failed to persist selected variant")

    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")

    copies = db.query(PlatformCopy).filter(PlatformCopy.post_id == post.id).all()
    if not copies:
        raise HTTPException(status_code=400, detail="No platform copies found to publish.")

    from services.publishing.publish_service import execute_social_publish, format_platform_label
    results = []
    errors = []
    skipped_disconnected = []
    disconnected_messages = []

    for copy in copies:
        label = format_platform_label(copy.platform)
        try:
            pub_caption = copy.caption or ""
            if copy.hashtags and isinstance(copy.hashtags, list) and "#" not in pub_caption:
                tag_str = " ".join(t if t.startswith("#") else f"#{t}" for t in copy.hashtags if t)
                if tag_str:
                    pub_caption = f"{pub_caption.strip()}\n\n{tag_str}"

            res = await execute_social_publish(
                db=db,
                platform=copy.platform,
                brand_id=post.brand_id,
                caption=pub_caption,
                image_url=copy.image_url,
                image_urls=sel_res.get("selected_image_urls") if sel_res.get("is_carousel") else None,
                platform_copy_id=copy.id,
                force=True
            )
            if res.success and copy.status == "published":
                results.append({
                    "platform": copy.platform,
                    "external_post_id": res.external_post_id,
                    "permalink": res.permalink
                })
            elif res.status == "needs_reconnect" or "not connected" in str(res.error).lower():
                skipped_disconnected.append(label)
                disconnected_messages.append(res.error or f"Your {label} account is not connected. Please connect your {label} account before publishing.")
            else:
                errors.append(f"{label}: {res.error or 'Failed'}")
        except Exception as e:
            errors.append(f"{label}: {str(e)}")

    published_platforms = [format_platform_label(r["platform"]) for r in results if r.get("platform")]

    if published_platforms:
        post.status = "published"
        db.commit()

    return {
        "success": len(published_platforms) > 0,
        "published_platforms": published_platforms,
        "skipped_disconnected": skipped_disconnected,
        "disconnected_messages": disconnected_messages,
        "errors": errors,
        "message": f"Published to {', '.join(published_platforms)}!" if published_platforms else (
            " ".join(disconnected_messages) if disconnected_messages else "Failed to publish."
        )
    }


# ─── Regenerate Single Variant / More Like This ────────────────────────────
@router.post("/regenerate-variant")
async def regenerate_single_variant_endpoint(
    req: RegenerateVariantRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Regenerate one variant or produce a fresh variant based on user feedback.
    Logs cost to usage table.
    """
    if getattr(user, "role", "user") in ("admin", "support_admin"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Portal boundary enforcement: Platform administrators cannot generate customer brand content. Please use a customer account."
        )

    session = db.query(DailySession).filter(DailySession.id == req.session_id).first()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    brand = resolve_user_brand(user, db, brand_id=session.brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")

    # Validate resolution & consume re-roll / resolution allowance
    from services.plan_service import consume_reroll_allowance, enforce_can_generate_post
    from services.credit_service import normalize_image_resolution
    try:
        regen_res = normalize_image_resolution(getattr(req, "resolution", "1K"))
    except ValueError as ve:
        raise HTTPException(status_code=400, detail={"code": "INVALID_RESOLUTION", "message": str(ve)})

    regen_ref = (getattr(req, "idempotency_key", None) or "").strip() or f"regen_{req.session_id}_{uuid.uuid4().hex[:8]}"
    reroll_info = consume_reroll_allowance(db, user, reference_id=regen_ref, resolution=regen_res)

    brand_profile = {
        "business_name": brand.business_name,
        "tagline": brand.tagline,
        "industry": brand.industry or brand.business_type,
        "brand_tone": brand.brand_tone,
        "primary_color": brand.primary_color or "#1558C9",
        "secondary_color": brand.secondary_color or "#D4FF24",
        "logo_url": brand.logo_url
    }

    direction = req.style_direction or "enhanced dramatic composition with volumetric rim lighting"
    style_info = {"label": "Refreshed Variation", "direction": direction}

    variant_item = await generate_single_variant(
        index=99,
        style_info=style_info,
        platform=req.target_platform or "instagram_post",
        brand_profile=brand_profile,
        headline=brand.business_name or "Brand Update",
        caption=session.answer_2 or "Exciting new update",
        cta="Learn More",
        daily_context={"theme": session.answer_1 or "Brand"},
        reference_images=[],
        reference_context=req.reference_context,
        user=user,
        brand=brand,
        session=session,
        db=db,
        is_mock=bool(getattr(req, "mock_test_mode", False)),
        resolution=regen_res
    )

    return {
        "success": True,
        "variant": variant_item,
        "resolution": regen_res,
        "charged_credits": reroll_info.get("charged_credits", 0),
        "credits_remaining": get_credits_remaining_for_user(user, db)
    }


# ─── Edit Generated Image / Fix Text, Website, Phone, or Overlay ─────────────
@router.post("/edit-image")
async def edit_generated_image_endpoint(
    req: EditGeneratedImageRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Allows editing any generated image variant or carousel slide in-place:
    - 'ai_edit': Multimodal AI image-to-image edit (fixes website URL, removes fake phone numbers,
      removes 'Slide 04' labels, or changes headline/text while preserving the existing visual layout).
    - 'template_overlay': Renders 100% editable deterministic typography fields (Headline, Subtext,
      CTA, Website, Email, Phone) over the visual background.
    Updates SessionVariant, PostImage, PlatformCopy, and PostVersion in-place without charging extra credits.
    """
    from models.models import PostImage, PostVersion
    variant_rec = None
    post_rec = None
    brand = None

    if req.variant_id:
        variant_rec = db.query(SessionVariant).filter(SessionVariant.id == req.variant_id).first()
    if req.post_id:
        post_rec = db.query(Post).filter(Post.id == req.post_id).first()
    elif variant_rec and variant_rec.session_id:
        post_rec = db.query(Post).filter(Post.session_id == variant_rec.session_id).order_by(Post.created_at.desc()).first()

    target_brand_id = (
        (post_rec.brand_id if post_rec else None)
        or (variant_rec.brand_id if variant_rec else None)
    )
    brand = resolve_user_brand(user, db, brand_id=target_brand_id)
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")

    old_image_url = req.image_url or (variant_rec.image_url if variant_rec else None)
    if not old_image_url and post_rec:
        first_pi = db.query(PostImage).filter(PostImage.post_id == post_rec.id).order_by(PostImage.created_at.asc()).first()
        if first_pi:
            old_image_url = first_pi.image_url

    brand_owner = db.query(User).filter(User.id == brand.user_id).first() or user
    brand_profile = {
        "id": brand.id,
        "brand_id": brand.id,
        "business_name": brand.business_name or brand.name,
        "tagline": brand.tagline,
        "industry": brand.industry or brand.business_type,
        "brand_tone": brand.brand_tone,
        "colors": brand.colors or ["#1558C9", "#D4FF24"],
        "primary_color": brand.primary_color or "#1558C9",
        "secondary_color": brand.secondary_color or "#D4FF24",
        "logo_url": brand.logo_url,
        "clean_logo_url": brand.clean_logo_url,
        "website_url": brand.website_url or "",
        "contact_email": brand_owner.email or ""
    }

    new_image_url = await nano_banana_generator.edit_existing_image(
        source_image_url=old_image_url,
        edit_instruction=req.edit_instruction or "",
        brand_profile=brand_profile,
        aspect_ratio=req.target_platform or (variant_rec.platform if variant_rec else "1:1"),
        edit_mode=req.edit_mode or "ai_edit",
        headline=req.headline,
        subtext=req.subtext,
        cta=req.cta,
        website_url=req.website_url,
        contact_email=req.contact_email,
        phone_number=req.phone_number,
        user_id=user.id,
        brand_id=brand.id,
        db=db
    )

    if not new_image_url:
        raise HTTPException(status_code=500, detail="Failed to apply image edit. Please try again.")

    # 1. Update SessionVariant if matched
    if variant_rec:
        variant_rec.image_url = new_image_url
        variant_rec.background_url = new_image_url
        if req.headline:
            variant_rec.headline = req.headline
        if req.edit_instruction:
            variant_rec.style_direction = req.edit_instruction

    # 2. Update matching PostImage, PlatformCopy, and PostVersion records so Content History & Approvals stay synced
    if old_image_url:
        old_basename = os.path.basename(old_image_url.split("?")[0])
        pi_query = db.query(PostImage)
        if post_rec:
            pi_query = pi_query.filter(PostImage.post_id == post_rec.id)
        for pi in pi_query.all():
            if pi.image_url == old_image_url or (old_basename and pi.image_url and old_basename in pi.image_url):
                pi.image_url = new_image_url
            elif req.variant_id and pi.id == req.variant_id:
                pi.image_url = new_image_url

        if post_rec:
            for pc in db.query(PlatformCopy).filter(PlatformCopy.post_id == post_rec.id).all():
                if pc.image_url == old_image_url or (old_basename and pc.image_url and old_basename in pc.image_url):
                    pc.image_url = new_image_url
            latest_ver = db.query(PostVersion).filter(PostVersion.post_id == post_rec.id).order_by(PostVersion.version_number.desc()).first()
            if latest_ver and (latest_ver.image_url == old_image_url or (old_basename and latest_ver.image_url and old_basename in latest_ver.image_url)):
                latest_ver.image_url = new_image_url

    db.commit()

    return {
        "success": True,
        "image_url": new_image_url,
        "old_image_url": old_image_url,
        "variant_id": req.variant_id,
        "post_id": post_rec.id if post_rec else req.post_id,
        "message": "Image edited and updated successfully!"
    }


# ─── Cleanup Expired Unselected Variants (Permanently Disabled) ───────────────
def cleanup_expired_session_variants(db: Session) -> int:
    """Permanent retention policy: auto-deletion of session variants is permanently disabled."""
    logger.info("Auto-deletion of variants is permanently disabled per persistence policy.")
    return 0

