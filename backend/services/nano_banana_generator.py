import os
import io
import time
import uuid
import base64
import asyncio
import traceback
import logging
import random
import urllib.parse
from typing import Dict, Any, Optional, Tuple, List
import httpx
from sqlalchemy.orm import Session

from config import GEMINI_API_KEY, IMAGE_MODEL
from services.storage import storage_service
from services.renderer.html_renderer import html_renderer
from database import SessionLocal

logger = logging.getLogger(__name__)


class GeminiBillingError(Exception):
    """Raised when the Gemini API key is missing or billing is not enabled."""
    pass


class NanoBananaGenerator:
    """
    AI-generated background generator using Google's Nano Banana 2.1 via Gemini API.
    - Model ID configured via env var IMAGE_MODEL (default: gemini-nano-banana-2.1)
    - Generates visual background/hero textures from brand kit and daily check-in context
    - Strictly forbids the model from rendering text or logos (handled by HTML overlay)
    - Supports aspect ratios: 1:1, 4:5, 9:16
    - Features timeout, exponential backoff retries, and fallback to gradient/solid background
    - Saves outputs to Cloudflare R2 and logs usage/cost to the database
    """

    # Google AI Studio / Gemini API native image pricing (gemini-nano-banana-2.1 / flash-image at 1K resolution):
    # Output tokens billed at ~$60/M tokens ≈ $0.067 per 1024x1024 image
    COST_PER_IMAGE_USD = 0.067

    def __init__(self):
        self._model_override = None
        self._api_key_override = None
        self.timeout_seconds = 60.0
        self.max_retries = 2
        self.last_error_message = None

    @property
    def model_id(self) -> str:
        if self._model_override:
            return self._model_override
        try:
            from services.admin_service import get_ai_credentials
            creds = get_ai_credentials()
            if creds.get("image_model"):
                m = str(creds["image_model"]).strip()
                return m if m.startswith("models/") else f"models/{m}"
        except Exception:
            pass
        return "models/gemini-nano-banana-2.1"

    @model_id.setter
    def model_id(self, val: str):
        self._model_override = val

    @property
    def api_key(self) -> str:
        if self._api_key_override is not None:
            return self._api_key_override
        try:
            from services.admin_service import get_ai_credentials
            creds = get_ai_credentials()
            if creds.get("gemini_api_key"):
                return creds["gemini_api_key"].strip().strip('"').strip("'")
        except Exception:
            pass
        return os.getenv("GEMINI_API_KEY", GEMINI_API_KEY or "").strip().strip('"').strip("'")

    @api_key.setter
    def api_key(self, val: str):
        self._api_key_override = val

    def get_active_model(self) -> str:
        """Dynamic read of IMAGE_MODEL to allow env changes without code edits."""
        return self.model_id

    def get_api_key(self) -> str:
        """Dynamic read of GEMINI_API_KEY."""
        return self.api_key

    def validate_api_key(self) -> None:
        """
        Validate presence of Gemini API key.
        Raises GeminiBillingError if missing or default placeholder.
        """
        key = self.get_api_key()
        if not key or key in ("your_gemini_api_key_here", "dummy_key", "test_key", ""):
            raise GeminiBillingError(
                "Gemini API key is missing or unconfigured. Image generation with Google's Nano Banana 2.1 "
                f"({self.get_active_model()}) requires a paid Gemini API key with billing enabled. "
                "Please configure a valid GEMINI_API_KEY with active Google Cloud billing in your environment."
            )

    def normalize_aspect_ratio(
        self,
        ratio_or_platform: Optional[str],
        resolution: str = "1K"
    ) -> Tuple[str, Tuple[int, int]]:
        """
        Map aspect ratio or social platform to supported ratios (1:1, 4:5, 9:16)
        and pixel dimensions scaled for 1K, 2K, or 4K resolution.
        """
        res_clean = str(resolution or "1K").strip().upper()
        scale = 4 if res_clean == "4K" else (2 if res_clean == "2K" else 1)

        if not ratio_or_platform:
            base = (1024, 1024) if scale > 1 else (1080, 1080)
            return "1:1", (base[0] * scale, base[1] * scale)

        cleaned = str(ratio_or_platform).lower().strip()

        if cleaned in ("1:1", "square", "instagram_post", "post"):
            base = (1024, 1024) if scale > 1 else (1080, 1080)
            return "1:1", (base[0] * scale, base[1] * scale)
        elif cleaned in ("4:5", "portrait", "feed_portrait", "linkedin", "linkedin_post", "facebook", "facebook_post"):
            base = (1024, 1280) if scale > 1 else (1080, 1350)
            return "4:5", (base[0] * scale, base[1] * scale)
        elif cleaned in ("9:16", "story", "instagram_story", "vertical", "reel", "tiktok", "tiktok_video"):
            base = (1080, 1920) if scale == 1 else ((1440, 2560) if scale == 2 else (2160, 3840))
            return "9:16", base

        base = (1024, 1024) if scale > 1 else (1080, 1080)
        return "1:1", (base[0] * scale, base[1] * scale)

    def build_background_prompt(
        self,
        brand_profile: Dict[str, Any],
        daily_context: Optional[Dict[str, Any]] = None,
        aspect_ratio: str = "1:1",
        reference_images: Optional[List[Dict[str, Any]]] = None,
        reference_context: Optional[str] = None,
        variant_style: Optional[str] = None,
        resolution: str = "1K"
    ) -> str:
        """
        Construct a background visual prompt using brand kit, daily check-in context,
        reference images (modes: 'use_photo' vs 'style_inspiration'), and variant composition styles.
        Explicitly instructs the model NOT to generate text or logos.
        """
        daily_context = daily_context or {}

        # Brand Kit Variables
        import re
        business_name = brand_profile.get("business_name") or brand_profile.get("name") or "Brand"
        industry = brand_profile.get("industry") or brand_profile.get("business_type") or "technology and business"
        tone = brand_profile.get("brand_tone") or "modern, authoritative, and clean"
        primary_color = brand_profile.get("primary_color") or "#1558C9"
        secondary_color = brand_profile.get("secondary_color") or "#D4FF24"
        raw_website = (brand_profile.get("website_url") or "").strip()
        clean_website = re.sub(r"^https?://", "", raw_website).rstrip("/") if raw_website else ""
        contact_email = (brand_profile.get("contact_email") or "").strip()

        def _strip_slide_markers(txt: str) -> str:
            if not txt:
                return ""
            cleaned = re.sub(
                r"\b(?:carousel\s+|part\s+)?slide\s*\d+\s*(?:(?:of|/)\s*\d+)?\s*[:\-–—.]?\s*",
                "",
                str(txt),
                flags=re.IGNORECASE,
            )
            cleaned = re.sub(r"\bpart\s+\d+\s+of\s+\d+\b[:\-–—.]?\s*", "", cleaned, flags=re.IGNORECASE)
            return cleaned.strip()

        # Daily Check-in Context
        focus = _strip_slide_markers(daily_context.get("answer_1") or daily_context.get("focus") or "")
        special_message = _strip_slide_markers(daily_context.get("answer_2") or daily_context.get("special_message") or "")
        theme = _strip_slide_markers(daily_context.get("theme") or daily_context.get("session_theme") or daily_context.get("topic") or focus or "growth and strategy")
        clean_ref_context = _strip_slide_markers(reference_context or "")

        context_clues = []
        if focus:
            context_clues.append(f"Subject theme: {focus}")
        if special_message:
            context_clues.append(f"Context notes: {special_message}")
        if clean_ref_context:
            context_clues.append(f"User Creative Context: {clean_ref_context}")

        # Reference Images Guidance
        ref_guidance = []
        if reference_images:
            for i, ref in enumerate(reference_images, 1):
                mode = ref.get("mode", "use_photo")
                if mode == "use_photo":
                    ref_guidance.append(
                        f"[Reference {i} - 'Use my photo' mode]: Preserve and enhance the exact subject/product from this reference image, "
                        f"elevating it into a premium studio presentation integrated with {primary_color} ambient lighting."
                    )
                else:  # style_inspiration
                    ref_guidance.append(
                        f"[Reference {i} - 'Style inspiration' mode]: Match the aesthetic mood, color harmony, and artistic lighting of this reference, "
                        f"but generate completely new content. STRICT RESTRICTION: Do NOT copy any logos, text, or identifiable persons from this reference."
                    )

        ref_section = " ".join(ref_guidance) if ref_guidance else ""

        ratio_desc = {
            "1:1": "square 1:1 framing with balanced central atmospheric composition",
            "4:5": "vertical 4:5 portrait composition with elegant perspective",
            "9:16": "tall 9:16 vertical composition with breathing room"
        }.get(aspect_ratio, "1:1 composition")

        # Composition / Angle / Mood variation prompt
        variant_angle = _strip_slide_markers(variant_style or "cinematic volumetric lighting with modern dynamic perspective")

        context_str = "; ".join(context_clues) if context_clues else f"Theme: {theme}"

        display_headline = _strip_slide_markers(daily_context.get("headline") or daily_context.get("theme") or theme)

        contact_rule = (
            f"STRICT CONTACT & WEBSITE ACCURACY RULE: Absolutely NEVER invent, guess, or hallucinate any phone number "
            f"(such as '+92 300 1234567' or placeholder numbers), WhatsApp number, fake email address, or unverified website URL. "
            f"Do NOT draw any phone number or phone icon badge unless the user explicitly wrote that exact phone number in their prompt. "
        )
        if clean_website:
            email_part = f" and verified email '{contact_email}'" if contact_email else ""
            contact_rule += (
                f"If a website URL or contact detail is displayed on the graphic, you MUST use ONLY the exact verified brand website "
                f"'{clean_website}'{email_part} character-for-character — never alter or expand the domain spelling "
                f"(for example, never write 'tntinnovations.com' when the verified website is '{clean_website}'). "
            )
        else:
            contact_rule += "Do NOT render any website URLs, email addresses, or phone numbers on the graphic unless explicitly provided in the user prompt. "

        res_label = str(resolution or "1K").strip().upper()
        if res_label not in ("1K", "2K", "4K"):
            res_label = "1K"

        prompt = (
            f"A stunning professional social media graphic and commercial visual masterpiece for {business_name}, "
            f"a brand in the {industry} industry with a {tone} aesthetic. "
            f"Central Subject & Core Message: '{display_headline}'. Visual context: {context_str}. "
            f"{ref_section} "
            f"Style & Composition: {variant_angle}, {ratio_desc}. "
            f"Color palette: Dynamic visual contrast with subtle luminous accents in {primary_color} and {secondary_color}, rich depth, and clean negative space. "
            f"{res_label} resolution, ultra-high definition, photorealistic, cinematic commercial studio lighting, "
            f"crisp details, depth of field, premium award-winning product and lifestyle presentation. "
            f"STRICT NO-SLIDE-NUMBER RULE: Absolutely NEVER write, print, draw, stamp, or render the word 'Slide', 'Slide 1', 'Slide 2', 'Slide 3', 'Slide 4', 'Slide 01', 'Slide 02', 'Slide 03', 'Slide 04', '1/4', 'Page', or any slide numbers, page numbers, or sequence indicators anywhere on the image canvas (including corners, footers, and headers). "
            f"{contact_rule}"
            f"STRICT LOGO RULE: Absolutely DO NOT draw, paint, simulate, or render ANY logo, emblem, brand icon, monogram, or watermark anywhere in the image canvas. The official authentic brand logo is overlaid separately by our system. Keep the top header and top corners completely clean and empty of all logos, emblems, and header text. Focus all visual artistry and headline typography strictly in the central canvas area."
        )
        return prompt

    async def _call_gemini_api(self, prompt: str, aspect_ratio: str, resolution: str = "1K") -> bytes:
        """
        Execute API call exclusively to gemini-nano-banana-2.1 with timeout and return raw PNG bytes.
        Calls the generateContent endpoint with responseModalities=['IMAGE'] and selected imageSize ('1K'|'2K'|'4K').
        """
        is_paid_allowed = os.getenv("ALLOW_PAID_GENERATION", "true").strip().lower() in ("true", "1", "yes")
        if not is_paid_allowed:
            logger.warning("Cost safety rule triggered: Paid image generation refused.")
            raise RuntimeError("Generation is disabled in this environment")

        self.validate_api_key()
        api_key = self.get_api_key()
        active_model = self.get_active_model()
        clean_model = active_model if active_model.startswith("models/") else f"models/{active_model}"

        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key
        }

        res_size = str(resolution or "1K").strip().upper()
        if res_size not in ("1K", "2K", "4K"):
            res_size = "1K"

        api_aspect_ratio = aspect_ratio if aspect_ratio in ("1:1", "4:5", "9:16", "16:9") else "1:1"
        content_url = f"https://generativelanguage.googleapis.com/v1beta/{clean_model}:generateContent?key={api_key}"
        content_payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseModalities": ["IMAGE"],
                "imageConfig": {
                    "imageSize": res_size,
                    "aspectRatio": api_aspect_ratio
                }
            }
        }

        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            res = await client.post(content_url, json=content_payload, headers=headers)
            if res.status_code == 200:
                data = res.json()
                candidates = data.get("candidates", [])
                if candidates:
                    parts = candidates[0].get("content", {}).get("parts", [])
                    for part in parts:
                        inline = part.get("inlineData", {})
                        if inline.get("data"):
                            return base64.b64decode(inline["data"])
                raise Exception(f"{clean_model} returned 200 OK but no image was found in response.")
            elif res.status_code in (400, 401, 402, 403, 429):
                err_text = res.text
                if any(kw in err_text.lower() for kw in ("billing", "quota", "resource_exhausted", "permission_denied", "payment", "depleted")):
                    raise GeminiBillingError(
                        f"Gemini API image generation failed ({res.status_code}): Billing must be enabled on your "
                        f"Google Cloud / AI Studio project for model '{clean_model}'. Details: {err_text}"
                    )
                raise Exception(f"{clean_model} error ({res.status_code}): {err_text}")
            else:
                raise Exception(f"{clean_model} returned HTTP {res.status_code}: {res.text}")

    async def _call_free_pollinations_api(self, prompt: str, aspect_ratio: str, resolution: str = "1K") -> Optional[bytes]:
        """
        Free AI Image Generation using Pollinations.ai (Flux model).
        Requires zero API keys and produces high-resolution background visuals.
        """
        try:
            norm_ratio, (w, h) = self.normalize_aspect_ratio(aspect_ratio, resolution=resolution)
            # Create a concise, clean prompt suitable for URL query
            clean_prompt = prompt.replace("\n", " ").strip()
            # Focus on aesthetic visual keywords
            encoded_prompt = urllib.parse.quote(clean_prompt[:700])
            seed = random.randint(1000, 999999)
            url = f"https://image.pollinations.ai/prompt/{encoded_prompt}?width={w}&height={h}&nologo=true&seed={seed}&model=flux"
            logger.info(f"🌸 [Free AI Image API] Requesting visual from Pollinations.ai Flux ({w}x{h})...")

            async with httpx.AsyncClient(timeout=45.0, follow_redirects=True) as client:
                res = await client.get(url)
                if res.status_code == 200 and len(res.content) > 1000:
                    logger.info(f"✓ [Free AI Image API] Successfully received {len(res.content)} bytes from Pollinations.ai")
                    return res.content
                else:
                    logger.warning(f"Pollinations.ai returned status {res.status_code}: {res.text[:200]}")
        except Exception as e:
            logger.error(f"Pollinations.ai free image generation error: {e}")
        return None

    async def generate_background_with_retry(
        self,
        prompt: str,
        aspect_ratio: str,
        resolution: str = "1K"
    ) -> bytes:
        """
        Execute image generation with timeout and exponential backoff retry.
        """
        last_error = None
        for attempt in range(1, self.max_retries + 1):
            try:
                logger.info(
                    f"🎨 [Attempt {attempt}/{self.max_retries}] Requesting {resolution} background from {self.get_active_model()} "
                    f"({aspect_ratio})..."
                )
                image_bytes = await self._call_gemini_api(prompt, aspect_ratio, resolution=resolution)
                if image_bytes and len(image_bytes) > 1000:
                    logger.info(
                        f"✓ Received {len(image_bytes)} bytes from {self.get_active_model()} on attempt {attempt}"
                    )
                    return image_bytes
            except GeminiBillingError as bill_err:
                # Do not retry on permanent billing/auth errors
                logger.error(f"❌ Gemini Billing Error: {bill_err}")
                raise bill_err
            except Exception as e:
                last_error = e
                logger.warning(f"⚠️ Image generation attempt {attempt} failed: {e}")
                if attempt < self.max_retries:
                    backoff = (2 ** (attempt - 1)) * 1.5
                    await asyncio.sleep(backoff)

        raise last_error or Exception("Image generation failed after maximum retries")

    def _log_usage(
        self,
        user_id: Optional[str],
        brand_id: Optional[str],
        model: str,
        prompt: str,
        aspect_ratio: str,
        media_url: Optional[str],
        status: str,
        error_message: Optional[str],
        duration_ms: int,
        db: Optional[Session] = None
    ) -> None:
        """Log per-generation cost, model usage, and outcome to the usage table."""
        from models.models import Usage
        should_close = False
        session = db
        if session is None:
            session = SessionLocal()
            should_close = True

        try:
            usage_record = Usage(
                id=str(uuid.uuid4()),
                user_id=user_id,
                brand_id=brand_id,
                feature="image_generation",
                model=model,
                prompt=prompt,
                aspect_ratio=aspect_ratio,
                media_url=media_url,
                cost=self.COST_PER_IMAGE_USD if (status == "success" and "pollinations" not in model.lower()) else 0.0,
                credits_used=1 if status == "success" else 0,
                status=status,
                error_message=error_message,
                duration_ms=duration_ms
            )
            session.add(usage_record)
            session.commit()
            logger.info(
                f"📊 Logged generation usage: Model={model}, Status={status}, "
                f"Cost=${usage_record.cost:.3f}, Duration={duration_ms}ms"
            )
        except Exception as log_err:
            logger.error(f"Failed to record generation usage: {log_err}")
            session.rollback()
        finally:
            if should_close:
                session.close()

    async def generate_background(
        self,
        brand_profile: Dict[str, Any],
        daily_context: Optional[Dict[str, Any]] = None,
        aspect_ratio: str = "1:1",
        user_id: Optional[str] = None,
        brand_id: Optional[str] = None,
        reference_images: Optional[List[Dict[str, Any]]] = None,
        reference_context: Optional[str] = None,
        variant_style: Optional[str] = None,
        resolution: str = "1K",
        db: Optional[Session] = None
    ) -> Optional[str]:
        """
        High-level orchestrator:
        1. Formulates prompt from brand kit, daily check-in, reference images & modes, variant composition style, and resolution.
        2. Normalizes aspect ratio to 1:1, 4:5, or 9:16 with target resolution ('1K', '2K', '4K').
        3. Calls image generation: tries Gemini Nano Banana 2.1 or free Pollinations Flux fallback.
        4. Composites brand kit authentic logo if available.
        5. Saves output and logs usage to DB.
        """
        norm_res = str(resolution or "1K").strip().upper()
        if norm_res not in ("1K", "2K", "4K"):
            norm_res = "1K"
        norm_ratio, (w, h) = self.normalize_aspect_ratio(aspect_ratio, resolution=norm_res)
        prompt = self.build_background_prompt(
            brand_profile=brand_profile,
            daily_context=daily_context,
            aspect_ratio=norm_ratio,
            reference_images=reference_images,
            reference_context=reference_context,
            variant_style=variant_style,
            resolution=norm_res
        )
        model_name = self.get_active_model()
        start_time = time.time()

        image_bytes = None
        used_model = model_name

        has_gemini_key = bool(self.get_api_key() and self.get_api_key() not in ("your_gemini_api_key_here", "dummy_key", "test_key", ""))
        prefer_free = os.getenv("USE_FREE_IMAGE_GEN", "false").strip().lower() in ("true", "1", "yes")

        # 1. If prefer_free is enabled or no Gemini API key is configured, use free Pollinations Flux directly
        if prefer_free or not has_gemini_key:
            logger.info(f"🌸 Using free AI image generation API (Pollinations Flux, {norm_res})...")
            image_bytes = await self._call_free_pollinations_api(prompt, norm_ratio, resolution=norm_res)
            if image_bytes:
                used_model = f"pollinations-flux ({norm_res})"

        # 2. Otherwise, attempt Gemini API with retry
        if not image_bytes and has_gemini_key and not prefer_free:
            try:
                image_bytes = await self.generate_background_with_retry(prompt, norm_ratio, resolution=norm_res)
                used_model = f"{model_name} ({norm_res})"
            except GeminiBillingError as bill_err:
                logger.warning(f"⚠️ Gemini API billing error ({bill_err}). Falling back to free Pollinations API...")
                image_bytes = await self._call_free_pollinations_api(prompt, norm_ratio, resolution=norm_res)
                if image_bytes:
                    used_model = f"pollinations-flux ({norm_res} Fallback)"
            except Exception as gemini_err:
                logger.warning(f"⚠️ Gemini API failed ({gemini_err}). Falling back to free Pollinations API...")
                image_bytes = await self._call_free_pollinations_api(prompt, norm_ratio, resolution=norm_res)
                if image_bytes:
                    used_model = f"pollinations-flux ({norm_res} Fallback)"

        # 3. If all image generators failed, fall back to CSS template gradient
        if not image_bytes:
            elapsed_ms = int((time.time() - start_time) * 1000)
            logger.warning("Falling back to CSS ambient/solid background.")
            self.last_error_message = "Content styled with brand color palette."
            self._log_usage(
                user_id=user_id,
                brand_id=brand_id,
                model=model_name,
                prompt=prompt,
                aspect_ratio=norm_ratio,
                media_url=None,
                status="fallback",
                error_message="Image generation failed across providers",
                duration_ms=elapsed_ms,
                db=db
            )
            return None

        try:
            # Composite authentic Brand Kit logo onto the post image
            image_bytes = await self._composite_brand_logo(image_bytes, brand_profile, brand_id=brand_id)

            # Upload to Cloudflare R2 or local storage
            filename = f"bg_{uuid.uuid4().hex[:10]}.png"
            public_url = storage_service.upload_image(image_bytes, filename)

            elapsed_ms = int((time.time() - start_time) * 1000)

            # Log successful usage
            self._log_usage(
                user_id=user_id,
                brand_id=brand_id,
                model=used_model,
                prompt=prompt,
                aspect_ratio=norm_ratio,
                media_url=public_url,
                status="success",
                error_message=None,
                duration_ms=elapsed_ms,
                db=db
            )

            return public_url
        except Exception as proc_err:
            logger.error(f"Post processing/storage error: {proc_err}")
            return None

    async def _composite_brand_logo(self, image_bytes: bytes, brand_profile: Dict[str, Any], brand_id: Optional[str] = None) -> bytes:
        """
        Overlay the brand's authentic uploaded logo from Brand Kit onto the generated image.
        Uses PIL to gracefully composite transparent RGBA logo with soft ambient backing.
        """
        if not image_bytes or not brand_profile:
            return image_bytes

        try:
            import io
            from PIL import Image, ImageFilter, ImageDraw

            backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            resolved_brand_id = brand_id or brand_profile.get("id") or brand_profile.get("brand_id")
            logo_bytes = None

            # 1. Prefer local original high-res transparent PNG if saved
            if resolved_brand_id:
                orig_path = os.path.join(backend_dir, "processed_images", f"{resolved_brand_id}_original.png")
                if os.path.exists(orig_path):
                    with open(orig_path, "rb") as f:
                        logo_bytes = f.read()

            # 2. Check clean_logo_url and logo_url
            if not logo_bytes:
                raw_logo = brand_profile.get("logo_url") or ""
                clean_logo = brand_profile.get("clean_logo_url") or ""
                
                # Check candidate URLs/filenames (prioritize PNG for transparency)
                candidates = []
                for u in [clean_logo, raw_logo]:
                    if u and u.lower().endswith(".png"):
                        candidates.append(u)
                for u in [clean_logo, raw_logo]:
                    if u and u not in candidates:
                        candidates.append(u)

                for target_url in candidates:
                    if not target_url:
                        continue
                    # Check local files first
                    filename = os.path.basename(target_url.split("?")[0])
                    candidate_paths = [
                        os.path.join(backend_dir, "processed_images", filename),
                        os.path.join(backend_dir, "posts", filename),
                        os.path.join(backend_dir, "static", filename),
                    ]
                    for cp in candidate_paths:
                        if os.path.exists(cp):
                            with open(cp, "rb") as f:
                                logo_bytes = f.read()
                            break
                    if logo_bytes:
                        break

                    # Check HTTP download
                    if target_url.startswith("http"):
                        try:
                            async with httpx.AsyncClient(timeout=6.0, follow_redirects=True) as client:
                                resp = await client.get(target_url)
                                if resp.status_code == 200 and len(resp.content) > 100:
                                    logo_bytes = resp.content
                                    break
                        except Exception as dl_err:
                            logger.warning(f"Could not download logo from {target_url}: {dl_err}")

            if not logo_bytes:
                logger.info("No brand logo bytes found to composite.")
                return image_bytes

            # 3. Open images and automatically remove background if logo is not already transparent
            base_img = Image.open(io.BytesIO(image_bytes)).convert("RGBA")
            logo_raw = Image.open(io.BytesIO(logo_bytes))

            needs_bg_removal = logo_raw.mode != "RGBA"
            if not needs_bg_removal:
                alpha_ch = logo_raw.split()[3]
                corners = [
                    alpha_ch.getpixel((0, 0)),
                    alpha_ch.getpixel((max(0, logo_raw.width - 1), 0)),
                    alpha_ch.getpixel((0, max(0, logo_raw.height - 1))),
                    alpha_ch.getpixel((max(0, logo_raw.width - 1), max(0, logo_raw.height - 1))),
                ]
                if all(c > 240 for c in corners):
                    needs_bg_removal = True

            if needs_bg_removal:
                from services.image_processor import remove_background
                cleaned_bytes = remove_background(logo_bytes)
                if cleaned_bytes:
                    logo_raw = Image.open(io.BytesIO(cleaned_bytes)).convert("RGBA")
                else:
                    logo_raw = logo_raw.convert("RGBA")
            else:
                logo_raw = logo_raw.convert("RGBA")

            logo_img = logo_raw
            bw, bh = base_img.size
            lw, lh = logo_img.size

            if lw == 0 or lh == 0:
                return image_bytes

            # Target logo size: proportional width ~18% of canvas width, max height ~14% (preserves aspect ratio)
            target_w = max(110, int(bw * 0.18))
            target_max_h = max(75, int(bh * 0.14))

            scale = min(target_w / float(lw), target_max_h / float(lh))
            new_w = max(1, int(lw * scale))
            new_h = max(1, int(lh * scale))

            logo_resized = logo_img.resize((new_w, new_h), Image.Resampling.LANCZOS)

            # Padding: 4.5% of canvas width from top and left
            pad_x = int(bw * 0.045)
            pad_y = int(bh * 0.045)

            # 4. Composite the authentic brand kit logo cleanly with its natural alpha transparency
            # No artificial blurry bounding boxes, pill shapes, or square containers
            if logo_resized.mode == "RGBA":
                alpha = logo_resized.split()[3]
                shadow = Image.new("RGBA", (new_w + 16, new_h + 16), (0, 0, 0, 0))
                shadow_solid = Image.new("RGBA", (new_w, new_h), (0, 0, 0, 140))
                shadow.paste(shadow_solid, (8, 8), mask=alpha)
                shadow = shadow.filter(ImageFilter.GaussianBlur(4))
                base_img.paste(shadow, (pad_x - 8, pad_y - 8), mask=shadow)
                base_img.paste(logo_resized, (pad_x, pad_y), mask=logo_resized)
            else:
                base_img.paste(logo_resized, (pad_x, pad_y))

            output = io.BytesIO()
            base_img.save(output, format="PNG", quality=95)
            composited_bytes = output.getvalue()
            logger.info(f"✓ Successfully composited brand kit logo onto post image ({new_w}x{new_h} at {pad_x},{pad_y})")
            return composited_bytes

        except Exception as comp_err:
            logger.warning(f"Logo compositing encountered an error, keeping original background: {comp_err}")
            return image_bytes

    async def render_post_with_background(
        self,
        template_name: str,
        context: Dict[str, Any],
        brand_profile: Dict[str, Any],
        daily_context: Optional[Dict[str, Any]] = None,
        aspect_ratio: str = "1:1",
        user_id: Optional[str] = None,
        brand_id: Optional[str] = None,
        reference_images: Optional[List[Dict[str, Any]]] = None,
        reference_context: Optional[str] = None,
        variant_style: Optional[str] = None,
        db: Optional[Session] = None
    ) -> Tuple[bytes, str, Optional[str]]:
        """
        Full pipeline:
        1. Generate AI background via Nano Banana 2.1 (or fallback to None), incorporating references and variant styles.
        2. Inject `background_image_url` into template context.
        3. Render Playwright HTML/CSS template to crisp PNG bytes.
        4. Upload post PNG to R2.
        5. Return (png_bytes, public_post_url, background_image_url).
        """
        norm_ratio, (width, height) = self.normalize_aspect_ratio(aspect_ratio)

        # 1. Generate or fallback background image
        bg_url = await self.generate_background(
            brand_profile=brand_profile,
            daily_context=daily_context,
            aspect_ratio=norm_ratio,
            user_id=user_id,
            brand_id=brand_id,
            reference_images=reference_images,
            reference_context=reference_context,
            variant_style=variant_style,
            db=db
        )

        # 2. Enrich template context
        enriched_context = {
            **context,
            "background_image_url": bg_url,
            "aspect_ratio": norm_ratio,
            "width": width,
            "height": height
        }

        # 3. Render HTML to PNG via Playwright
        tpl_file = template_name if template_name.endswith(".html") else f"{template_name}.html"
        png_bytes = await html_renderer.render_template(
            template_name=tpl_file,
            context=enriched_context,
            width=width,
            height=height
        )

        # 4. Upload post to R2
        filename = f"post_{norm_ratio.replace(':', '_')}_{uuid.uuid4().hex[:10]}.png"
        post_url = storage_service.upload_image(png_bytes, filename)

        return png_bytes, post_url, bg_url

    async def _load_source_image_bytes(self, source_image_url: Optional[str]) -> Optional[bytes]:
        """Resolve local disk or remote HTTP image bytes for image-to-image editing."""
        if not source_image_url:
            return None
        try:
            backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            filename = os.path.basename(source_image_url.split("?")[0])
            candidate_paths = [
                os.path.join(backend_dir, "posts", filename),
                os.path.join(backend_dir, "media", "posts", filename),
                os.path.join(backend_dir, "processed_images", filename),
                os.path.join(backend_dir, "static", filename),
            ]
            for cp in candidate_paths:
                if os.path.isfile(cp):
                    with open(cp, "rb") as f:
                        return f.read()
            if source_image_url.startswith("http"):
                async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as client:
                    resp = await client.get(source_image_url)
                    if resp.status_code == 200 and len(resp.content) > 500:
                        return resp.content
        except Exception as e:
            logger.warning(f"Could not load source image bytes from {source_image_url}: {e}")
        return None

    async def edit_existing_image(
        self,
        source_image_url: Optional[str],
        edit_instruction: str,
        brand_profile: Dict[str, Any],
        aspect_ratio: str = "1:1",
        edit_mode: str = "ai_edit",
        headline: Optional[str] = None,
        subtext: Optional[str] = None,
        cta: Optional[str] = None,
        website_url: Optional[str] = None,
        contact_email: Optional[str] = None,
        phone_number: Optional[str] = None,
        user_id: Optional[str] = None,
        brand_id: Optional[str] = None,
        db: Optional[Session] = None
    ) -> Optional[str]:
        """
        Edit an existing generated image or render an editable text-field overlay template:
        - Mode 'ai_edit': Uses gemini-nano-banana-2.1 multimodal image-to-image editing to modify
          text, website URL, email, phone number, or visual details on the existing image while
          preserving its design and layout, or removes unwanted elements like 'Slide 04' or fake phone numbers.
        - Mode 'template_overlay': Renders crisp, 100% deterministic editable HTML/CSS typography fields
          (Headline, Subtext, CTA, Website, Email, Phone) via Playwright over a clean brand backdrop.
        """
        import re
        norm_ratio, (w, h) = self.normalize_aspect_ratio(aspect_ratio)
        raw_web = (website_url if website_url is not None else (brand_profile.get("website_url") or "")).strip()
        clean_web = re.sub(r"^https?://", "", raw_web).rstrip("/") if raw_web else ""
        clean_email = (contact_email if contact_email is not None else (brand_profile.get("contact_email") or "")).strip()
        clean_phone = (phone_number or "").strip()

        # Mode B: Deterministic Editable Text Overlay Template (100% exact user fields)
        if edit_mode == "template_overlay":
            try:
                from services.image_generator import image_generator
                contact_parts = []
                if clean_web:
                    contact_parts.append(clean_web)
                if clean_email:
                    contact_parts.append(clean_email)
                if clean_phone:
                    contact_parts.append(clean_phone)
                footer_cta = cta or (" • ".join(contact_parts) if contact_parts else "Learn More")
                composed_text = (headline or brand_profile.get("business_name") or "Brand Update").strip()
                if subtext:
                    composed_text = f"{composed_text}\n{subtext.strip()}"
                png_bytes = await image_generator.create_branded_post_async(
                    brand_profile={
                        **brand_profile,
                        "website_url": clean_web,
                    },
                    post_text=composed_text,
                    platform=aspect_ratio,
                    cta=footer_cta,
                    template_style="announcement",
                    background_image_url=source_image_url,
                    aspect_ratio=norm_ratio,
                )
                if png_bytes:
                    filename = f"editable_tpl_{uuid.uuid4().hex[:10]}.png"
                    return storage_service.upload_image(png_bytes, filename)
            except Exception as tpl_err:
                logger.warning(f"Template overlay render fallback error: {tpl_err}")

        # Mode A: AI Multimodal In-Place Image Edit on the existing image
        source_bytes = await self._load_source_image_bytes(source_image_url)
        instruction_parts = []
        if edit_instruction and edit_instruction.strip():
            instruction_parts.append(edit_instruction.strip())
        if headline and headline.strip():
            instruction_parts.append(f"Set the main headline text to: '{headline.strip()}'.")
        if subtext and subtext.strip():
            instruction_parts.append(f"Set the subheadline/supporting text to: '{subtext.strip()}'.")
        if cta and cta.strip():
            instruction_parts.append(f"Set the call-to-action text to: '{cta.strip()}'.")
        if website_url is not None:
            if clean_web:
                instruction_parts.append(f"Ensure any website URL shown reads EXACTLY '{clean_web}' (replace any wrong website URL).")
            else:
                instruction_parts.append("Remove any website URL badge from the image.")
        if contact_email is not None:
            if clean_email:
                instruction_parts.append(f"Ensure any email address shown reads EXACTLY '{clean_email}'.")
            else:
                instruction_parts.append("Remove any email address badge from the image.")
        if phone_number is not None:
            if clean_phone:
                instruction_parts.append(f"Ensure the phone number shown reads EXACTLY '{clean_phone}'.")
            else:
                instruction_parts.append("Completely REMOVE any phone number or WhatsApp number badge (such as '+92 300 1234567') from the image.")

        full_edit_directive = " ".join(instruction_parts) or "Clean up the image text, remove any slide numbers ('Slide 04', 'Slide 3', etc.), remove any fake phone numbers, and use only accurate brand details."

        edit_prompt = (
            f"Edit this existing social media graphic while keeping the exact same visual composition, background artwork, colors, and aesthetic style. "
            f"Apply these exact modifications to the image: {full_edit_directive} "
            f"STRICT RULES: "
            f"1) Completely remove and NEVER display any 'Slide 1', 'Slide 2', 'Slide 3', 'Slide 4', 'Slide 03', 'Slide 04', 'Slide X of Y', or any slide/page numbers anywhere on the image. "
            f"2) Never display any fake or placeholder phone numbers (like '+92 300 1234567') unless explicitly specified above. "
            f"3) Keep the top-left corner clean for our official brand logo overlay."
        )

        edited_bytes = None
        has_gemini_key = bool(self.get_api_key() and self.get_api_key() not in ("your_gemini_api_key_here", "dummy_key", "test_key", ""))

        if source_bytes and has_gemini_key:
            try:
                api_key = self.get_api_key()
                active_model = self.get_active_model()
                clean_model = active_model if active_model.startswith("models/") else f"models/{active_model}"
                api_aspect_ratio = norm_ratio if norm_ratio in ("1:1", "4:5", "9:16", "16:9") else "1:1"
                content_url = f"https://generativelanguage.googleapis.com/v1beta/{clean_model}:generateContent?key={api_key}"
                b64_img = base64.b64encode(source_bytes).decode("utf-8")
                payload = {
                    "contents": [
                        {
                            "parts": [
                                {"inlineData": {"mimeType": "image/png", "data": b64_img}},
                                {"text": edit_prompt},
                            ]
                        }
                    ],
                    "generationConfig": {
                        "responseModalities": ["IMAGE"],
                        "imageConfig": {
                            "imageSize": "1K",
                            "aspectRatio": api_aspect_ratio,
                        },
                    },
                }
                headers = {"Content-Type": "application/json", "x-goog-api-key": api_key}
                async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                    res = await client.post(content_url, json=payload, headers=headers)
                    if res.status_code == 200:
                        data = res.json()
                        for cand in data.get("candidates", []):
                            for part in cand.get("content", {}).get("parts", []):
                                inline = part.get("inlineData", {})
                                if inline.get("data"):
                                    edited_bytes = base64.b64decode(inline["data"])
                                    break
                    else:
                        logger.warning(f"Multimodal image edit returned {res.status_code}: {res.text[:250]}")
            except Exception as mm_err:
                logger.warning(f"Multimodal image edit error, falling back to guided regeneration: {mm_err}")

        # Fallback if multimodal edit was unavailable: regenerate with the exact edit instructions
        if not edited_bytes:
            return await self.generate_background(
                brand_profile={
                    **brand_profile,
                    "website_url": clean_web,
                    "contact_email": clean_email,
                },
                daily_context={
                    "headline": headline or brand_profile.get("business_name") or "Brand Update",
                    "focus": full_edit_directive,
                    "special_message": subtext or full_edit_directive,
                    "theme": headline or full_edit_directive,
                },
                aspect_ratio=norm_ratio,
                user_id=user_id,
                brand_id=brand_id,
                reference_context=full_edit_directive,
                db=db,
            )

        # Composite official Brand Kit logo and upload
        edited_bytes = await self._composite_brand_logo(edited_bytes, brand_profile, brand_id=brand_id)
        filename = f"edited_{uuid.uuid4().hex[:10]}.png"
        return storage_service.upload_image(edited_bytes, filename)


# Global instance
nano_banana_generator = NanoBananaGenerator()
