import os
import re
import logging
import time
import httpx
from typing import Optional, Dict, Any, List

from models.models import SocialAccount
from services.publishing.base import PlatformPublisher, PublishResult, MetricsResult
from services.encryption import decrypt_token

logger = logging.getLogger(__name__)

LINKEDIN_API_BASE = "https://api.linkedin.com"
LINKEDIN_VERSION = os.getenv("LINKEDIN_VERSION", "202601").strip()


class LinkedInPublisher(PlatformPublisher):
    """LinkedIn Posts API adapter supporting text, single image, and multi-image carousel publications."""

    def _get_token(self, account: SocialAccount) -> str:
        return decrypt_token(account.access_token_encrypted)

    async def _load_image_bytes(self, image_url: str, client: httpx.AsyncClient) -> Optional[bytes]:
        """Resiliently load image bytes from local disk, static/media directories, or HTTP/HTTPS URL."""
        if not image_url:
            return None
        # 1. Direct local file check
        if os.path.exists(image_url) and os.path.isfile(image_url):
            try:
                with open(image_url, "rb") as f:
                    return f.read()
            except Exception as fe:
                logger.warning(f"Failed to read local image file {image_url}: {fe}")

        # 2. Check backend processed_images and static directories by filename
        filename = os.path.basename(image_url.split("?")[0])
        backend_dir = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        for folder in ["processed_images", "static"]:
            candidate = os.path.join(backend_dir, folder, filename)
            if os.path.exists(candidate) and os.path.isfile(candidate):
                try:
                    with open(candidate, "rb") as f:
                        return f.read()
                except Exception as fe:
                    logger.warning(f"Failed to read image from {candidate}: {fe}")

        # 3. HTTP / HTTPS fetch
        if image_url.startswith("http://") or image_url.startswith("https://"):
            try:
                res = await client.get(image_url)
                if res.status_code == 200:
                    return res.content
            except Exception as he:
                logger.warning(f"Failed to fetch image via HTTP {image_url}: {he}")
        return None

    async def _resolve_author_urn(self, account: SocialAccount, client: httpx.AsyncClient, token: str) -> str:
        author_id = str(account.account_id or "").strip()
        meta = account.metadata_json or {}
        is_org = bool(meta.get("is_organization") or "company" in str(account.account_name or "").lower())

        # If this is specifically a Personal Profile account, use member person URN
        if not is_org and ("person" in author_id.lower() or not author_id.isdigit()):
            clean_member_id = author_id.replace("urn:li:person:", "").strip()
            if clean_member_id:
                return f"urn:li:person:{clean_member_id}"

        org_urn = str(meta.get("org_urn") or "").strip()
        env_org = os.getenv("LINKEDIN_ORGANIZATION_ID", "").strip()

        # 1. Check if any property already has a pure numeric organization ID
        for candidate in [author_id, org_urn, env_org]:
            if "organization:" in candidate:
                clean_num = re.sub(r'[^0-9]', '', candidate)
                if clean_num and len(clean_num) >= 5:
                    return f"urn:li:organization:{clean_num}"

        if is_org and author_id.isdigit():
            return f"urn:li:organization:{author_id}"

        clean_env_digits = re.sub(r'[^0-9]', '', env_org)
        if clean_env_digits and len(clean_env_digits) >= 5:
            return f"urn:li:organization:{clean_env_digits}"

        # 2. Extract potential vanity name / company URL slug (e.g. 'tnt-innov' from 'linkedin.com/company/tnt-innov/admin')
        slug = None
        for candidate in [env_org, author_id, org_urn]:
            if not candidate:
                continue
            if "company/" in candidate:
                match = re.search(r'company/([a-zA-Z0-9_-]+)', candidate)
                if match:
                    slug = match.group(1).rstrip('.')
                    break
            elif not candidate.isdigit() and "li_" not in candidate and "person" not in candidate and len(candidate) < 60:
                clean_slug = candidate.split('/')[-1].rstrip('.').strip()
                if clean_slug and clean_slug.lower() not in ("linkedin", "company", "true", "none", "admin"):
                    slug = clean_slug

        # If slug found (e.g. 'tnt-innov'), look up numeric ID via LinkedIn vanityName endpoints
        if slug:
            try:
                for base_url in [
                    f"{LINKEDIN_API_BASE}/rest/organizations?q=vanityName&vanityName={slug}",
                    f"{LINKEDIN_API_BASE}/v2/organizations?q=vanityName&vanityName={slug}"
                ]:
                    req_headers = {"Authorization": f"Bearer {token}", "X-Restli-Protocol-Version": "2.0.0"}
                    if "/rest/" in base_url:
                        req_headers["LinkedIn-Version"] = LINKEDIN_VERSION
                    vn_res = await client.get(base_url, headers=req_headers)
                    if vn_res.status_code == 200:
                        elems = vn_res.json().get("elements", [])
                        if elems and elems[0].get("id"):
                            found_id = str(elems[0]["id"])
                            logger.info(f"Resolved LinkedIn Organization ID {found_id} for vanity name '{slug}'")
                            return f"urn:li:organization:{found_id}"
            except Exception as ve:
                logger.warning(f"Error querying LinkedIn vanityName for '{slug}': {ve}")

        # 3. Dynamic lookup from LinkedIn API via roleAssignee (REST organizationAcls and legacy v2)
        try:
            res = await client.get(
                f"{LINKEDIN_API_BASE}/rest/organizationAcls?q=roleAssignee",
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Restli-Protocol-Version": "2.0.0",
                    "LinkedIn-Version": LINKEDIN_VERSION
                }
            )
            if res.status_code == 200:
                elements = res.json().get("elements", [])
                for elem in elements:
                    target = elem.get("organization") or elem.get("organizationalTarget", "")
                    clean_num = re.sub(r'[^0-9]', '', target)
                    if clean_num:
                        logger.info(f"Auto-resolved LinkedIn Organization URN: urn:li:organization:{clean_num}")
                        return f"urn:li:organization:{clean_num}"
            else:
                v2_res = await client.get(
                    f"{LINKEDIN_API_BASE}/v2/organizationalEntityAcls?q=roleAssignee",
                    headers={"Authorization": f"Bearer {token}", "X-Restli-Protocol-Version": "2.0.0"}
                )
                if v2_res.status_code == 200:
                    elements = v2_res.json().get("elements", [])
                    for elem in elements:
                        target = elem.get("organizationalTarget") or elem.get("organization", "")
                        clean_num = re.sub(r'[^0-9]', '', target)
                        if clean_num:
                            logger.info(f"Auto-resolved LinkedIn Organization URN from v2: urn:li:organization:{clean_num}")
                            return f"urn:li:organization:{clean_num}"
        except Exception as e:
            logger.warning(f"Error auto-resolving LinkedIn org URN: {e}")

        # 4. Check DB for ANY active company account for this brand with numeric ID
        try:
            from database import SessionLocal
            db = SessionLocal()
            org_accs = db.query(SocialAccount).filter(
                SocialAccount.brand_id == account.brand_id,
                SocialAccount.platform == "linkedin",
                SocialAccount.is_active == True
            ).all()
            for oa in org_accs:
                oa_meta = oa.metadata_json or {}
                oa_id = str(oa.account_id or "").strip()
                if oa_meta.get("is_organization") or "company" in str(oa.account_name or "").lower() or "organization:" in oa_id:
                    clean_num = re.sub(r'[^0-9]', '', oa_id) or re.sub(r'[^0-9]', '', str(oa_meta.get("org_urn") or ""))
                    if clean_num and len(clean_num) >= 5:
                        db.close()
                        return f"urn:li:organization:{clean_num}"
            db.close()
        except Exception:
            pass

        # 5. If author_id has at least 5 digits, treat as numeric organization ID
        clean_num = re.sub(r'[^0-9]', '', author_id)
        if clean_num and len(clean_num) >= 5 and "person" not in author_id.lower():
            return f"urn:li:organization:{clean_num}"

        # 6. Fallback notice - DO NOT return an invalid non-numeric URN
        logger.warning(f"LinkedIn numeric company ID could not be auto-resolved for account {account.account_id}")
        return ""

    def _get_author_urn(self, account: SocialAccount) -> str:
        author_id = str(account.account_id or "").strip()
        if author_id.startswith("urn:li:organization:") and author_id.split(":")[-1].isdigit():
            return author_id
        env_org_id = os.getenv("LINKEDIN_ORGANIZATION_ID", "").strip()
        if env_org_id:
            clean_digits = re.sub(r'[^0-9]', '', env_org_id)
            if clean_digits:
                return f"urn:li:organization:{clean_digits}"
        return f"urn:li:person:{author_id}"

    def _format_linkedin_error(self, data: dict, fallback_text: str) -> str:
        if not isinstance(data, dict):
            return fallback_text
        msg = data.get("message") or fallback_text
        err_details = data.get("errorDetails") or {}
        input_errors = err_details.get("inputErrors") or []
        if input_errors:
            details = []
            for ie in input_errors:
                field = (ie.get("field") or {}).get("name") or ie.get("fieldPath") or ""
                desc = ie.get("description") or ie.get("code") or ""
                details.append(f"{field}: {desc}" if field else desc)
            if details:
                return f"{msg} ({'; '.join(details)})"
        return msg

    async def publish_text(self, text: str, account: SocialAccount) -> PublishResult:
        start_time = time.time()
        token = self._get_token(account)
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": LINKEDIN_VERSION,
            "Content-Type": "application/json"
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                author = await self._resolve_author_urn(account, client, token)
                sanitized_payload = {"author": author, "text_length": len(text)}
                if not author:
                    return PublishResult(
                        success=False,
                        status="Failed",
                        error="Could not resolve LinkedIn Company Page ID or Personal Profile URN. Please reconnect LinkedIn or link your Company Page in Settings.",
                        error_code="MISSING_ORGANIZATION_ID",
                        http_status=400,
                        duration_ms=0,
                        sanitized_payload=sanitized_payload
                    )
                payload = {
                    "author": author,
                    "commentary": text,
                    "visibility": "PUBLIC",
                    "distribution": {
                        "feedDistribution": "MAIN_FEED",
                        "targetEntities": [],
                        "thirdPartyDistributionChannels": []
                    },
                    "lifecycleState": "PUBLISHED",
                    "isReshareDisabledByAuthor": False
                }
                res = await client.post(f"{LINKEDIN_API_BASE}/rest/posts", json=payload, headers=headers)
                duration_ms = int((time.time() - start_time) * 1000)

                if res.status_code in (200, 201):
                    post_id = res.headers.get("x-restli-id") or res.headers.get("x-linkedin-id")
                    if not post_id:
                        data = res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
                        post_id = data.get("id")

                    if post_id:
                        permalink = f"https://www.linkedin.com/feed/update/{post_id}"
                        return PublishResult(
                            success=True,
                            status="Published",
                            external_post_id=post_id,
                            permalink=permalink,
                            http_status=res.status_code,
                            duration_ms=duration_ms,
                            sanitized_payload=sanitized_payload
                        )

                data = res.json() if res.headers.get("content-type", "").startswith("application/json") else {}
                err_msg = self._format_linkedin_error(data, res.text)
                err_code = str(data.get("status", res.status_code))
                status = "needs_reconnect" if res.status_code in (401, 403) else "Failed"
                return PublishResult(
                    success=False,
                    status=status,
                    error=err_msg,
                    error_code=err_code,
                    http_status=res.status_code,
                    duration_ms=duration_ms,
                    sanitized_payload=sanitized_payload,
                    raw_response=data
                )
        except Exception as e:
            logger.error(f"LinkedIn publish_text error: {e}")
            return PublishResult(
                success=False,
                status="Failed",
                error=str(e),
                error_code="NETWORK_ERROR",
                duration_ms=int((time.time() - start_time) * 1000),
                sanitized_payload=sanitized_payload
            )

    async def publish_image(self, image_url: str, caption: str, account: SocialAccount) -> PublishResult:
        start_time = time.time()
        token = self._get_token(account)
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": LINKEDIN_VERSION,
            "Content-Type": "application/json"
        }

        async with httpx.AsyncClient(timeout=45.0) as client:
            author = await self._resolve_author_urn(account, client, token)
            sanitized_payload = {"author": author, "image_url": image_url, "caption_length": len(caption or "")}
            if not author:
                return PublishResult(
                    success=False,
                    status="Failed",
                    error="Could not resolve LinkedIn Company Page ID or Personal Profile URN. Please reconnect LinkedIn or link your Company Page in Settings.",
                    error_code="MISSING_ORGANIZATION_ID",
                    http_status=400,
                    duration_ms=0,
                    sanitized_payload=sanitized_payload
                )
            try:
                # Step 1: Initialize image upload
                init_url = f"{LINKEDIN_API_BASE}/rest/images?action=initializeUpload"
                init_payload = {
                    "initializeUploadRequest": {
                        "owner": author
                    }
                }
                init_res = await client.post(init_url, json=init_payload, headers=headers)
                
                if init_res.status_code == 200:
                    init_data = init_res.json().get("value", {})
                    upload_url = init_data.get("uploadUrl")
                    image_urn = init_data.get("image")

                    # Retrieve image bytes and upload to LinkedIn storage
                    img_bytes = await self._load_image_bytes(image_url, client)
                    if img_bytes and upload_url:
                        put_res = await client.put(upload_url, content=img_bytes, headers={"Authorization": f"Bearer {token}"})
                        if put_res.status_code not in (200, 201):
                            logger.error(f"LinkedIn image PUT to uploadUrl failed with status {put_res.status_code}: {put_res.text[:200]}")
                            return PublishResult(
                                success=False,
                                status="Failed",
                                error=f"LinkedIn image upload storage error (HTTP {put_res.status_code})",
                                error_code="IMAGE_UPLOAD_FAILED",
                                http_status=put_res.status_code,
                                duration_ms=int((time.time() - start_time) * 1000),
                                sanitized_payload=sanitized_payload
                            )

                        # Step 2: Create post referencing uploaded image URN
                        post_payload = {
                            "author": author,
                            "commentary": caption,
                            "visibility": "PUBLIC",
                            "distribution": {
                                "feedDistribution": "MAIN_FEED",
                                "targetEntities": [],
                                "thirdPartyDistributionChannels": []
                            },
                            "content": {
                                "media": {
                                    "altText": "Brandflux Creative",
                                    "id": image_urn
                                }
                            },
                            "lifecycleState": "PUBLISHED",
                            "isReshareDisabledByAuthor": False
                        }
                        post_res = await client.post(f"{LINKEDIN_API_BASE}/rest/posts", json=post_payload, headers=headers)
                        duration_ms = int((time.time() - start_time) * 1000)

                        if post_res.status_code in (200, 201):
                            post_id = post_res.headers.get("x-restli-id") or post_res.headers.get("x-linkedin-id") or image_urn
                            permalink = f"https://www.linkedin.com/feed/update/{post_id}"
                            return PublishResult(
                                success=True,
                                status="Published",
                                external_post_id=post_id,
                                permalink=permalink,
                                http_status=post_res.status_code,
                                duration_ms=duration_ms,
                                sanitized_payload=sanitized_payload
                            )
                        else:
                            post_err = post_res.json() if post_res.headers.get("content-type", "").startswith("application/json") else {}
                            err_msg = self._format_linkedin_error(post_err, post_res.text)
                            logger.error(f"LinkedIn /rest/posts error: {post_res.status_code} - {err_msg}")
                            status = "needs_reconnect" if post_res.status_code in (401, 403) else "Failed"
                            return PublishResult(
                                success=False,
                                status=status,
                                error=err_msg,
                                error_code=str(post_res.status_code),
                                http_status=post_res.status_code,
                                duration_ms=duration_ms,
                                sanitized_payload=sanitized_payload,
                                raw_response=post_err
                            )

                # If initialization failed
                duration_ms = int((time.time() - start_time) * 1000)
                init_err = init_res.json() if init_res.headers.get("content-type", "").startswith("application/json") else {}
                err_msg = self._format_linkedin_error(init_err, init_res.text)
                status = "needs_reconnect" if init_res.status_code in (401, 403) else "Failed"
                return PublishResult(
                    success=False,
                    status=status,
                    error=err_msg,
                    error_code=str(init_res.status_code),
                    http_status=init_res.status_code,
                    duration_ms=duration_ms,
                    sanitized_payload=sanitized_payload,
                    raw_response=init_err
                )

            except Exception as e:
                logger.error(f"LinkedIn publish_image error: {e}")
                return PublishResult(
                    success=False,
                    status="Failed",
                    error=str(e),
                    error_code="NETWORK_ERROR",
                    duration_ms=int((time.time() - start_time) * 1000),
                    sanitized_payload=sanitized_payload
                )

    async def publish_carousel(self, image_urls: List[str], caption: str, account: SocialAccount) -> PublishResult:
        """Publish a multi-image carousel post to LinkedIn REST Posts API."""
        if not image_urls:
            return await self.publish_text(caption, account)
        if len(image_urls) == 1:
            return await self.publish_image(image_urls[0], caption, account)

        start_time = time.time()
        token = self._get_token(account)
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": LINKEDIN_VERSION,
            "Content-Type": "application/json"
        }

        async with httpx.AsyncClient(timeout=60.0) as client:
            author = await self._resolve_author_urn(account, client, token)
            sanitized_payload = {"author": author, "image_count": len(image_urls), "caption_length": len(caption or "")}
            if not author:
                return PublishResult(
                    success=False,
                    status="Failed",
                    error="Could not resolve LinkedIn Company Page ID or Personal Profile URN. Please reconnect LinkedIn or link your Company Page in Settings.",
                    error_code="MISSING_ORGANIZATION_ID",
                    http_status=400,
                    duration_ms=0,
                    sanitized_payload=sanitized_payload
                )
            try:
                image_urns = []
                for img_url in image_urls[:9]:  # LinkedIn REST API supports up to 9 images
                    init_url = f"{LINKEDIN_API_BASE}/rest/images?action=initializeUpload"
                    init_res = await client.post(
                        init_url,
                        json={"initializeUploadRequest": {"owner": author}},
                        headers=headers
                    )
                    if init_res.status_code == 200:
                        init_data = init_res.json().get("value", {})
                        upload_url = init_data.get("uploadUrl")
                        urn = init_data.get("image")
                        img_bytes = await self._load_image_bytes(img_url, client)
                        if img_bytes and upload_url and urn:
                            put_res = await client.put(upload_url, content=img_bytes, headers={"Authorization": f"Bearer {token}"})
                            if put_res.status_code in (200, 201):
                                image_urns.append(urn)
                            else:
                                logger.error(f"Carousel image PUT failed for {img_url}: {put_res.status_code}")

                if not image_urns:
                    return await self.publish_image(image_urls[0], caption, account)

                # Create multiImage post
                post_payload = {
                    "author": author,
                    "commentary": caption,
                    "visibility": "PUBLIC",
                    "distribution": {
                        "feedDistribution": "MAIN_FEED",
                        "targetEntities": [],
                        "thirdPartyDistributionChannels": []
                    },
                    "content": {
                        "multiImage": {
                            "images": [{"id": urn, "altText": "Slide"} for urn in image_urns]
                        }
                    },
                    "lifecycleState": "PUBLISHED",
                    "isReshareDisabledByAuthor": False
                }
                post_res = await client.post(f"{LINKEDIN_API_BASE}/rest/posts", json=post_payload, headers=headers)
                duration_ms = int((time.time() - start_time) * 1000)

                if post_res.status_code in (200, 201):
                    post_id = post_res.headers.get("x-restli-id") or post_res.headers.get("x-linkedin-id") or image_urns[0]
                    permalink = f"https://www.linkedin.com/feed/update/{post_id}"
                    return PublishResult(
                        success=True,
                        status="Published",
                        external_post_id=post_id,
                        permalink=permalink,
                        http_status=post_res.status_code,
                        duration_ms=duration_ms,
                        sanitized_payload=sanitized_payload
                    )
                else:
                    data = post_res.json() if post_res.headers.get("content-type", "").startswith("application/json") else {}
                    err_msg = self._format_linkedin_error(data, post_res.text)
                    logger.error(f"LinkedIn carousel publish error: {post_res.status_code} - {err_msg}")
                    status = "needs_reconnect" if post_res.status_code in (401, 403) else "Failed"
                    return PublishResult(
                        success=False,
                        status=status,
                        error=f"LinkedIn carousel publish failed: {err_msg}",
                        error_code=str(post_res.status_code),
                        http_status=post_res.status_code,
                        duration_ms=duration_ms,
                        sanitized_payload=sanitized_payload,
                        raw_response=data
                    )
            except Exception as e:
                logger.error(f"LinkedIn publish_carousel error: {e}")
                return await self.publish_image(image_urls[0], caption, account)


    async def publish_story(self, media_url: str, account: SocialAccount) -> PublishResult:
        # LinkedIn native stories were sunset; post as standard vertical visual update
        return await self.publish_image(media_url, "Daily Update from Brandflux", account)

    async def get_metrics(self, external_post_id: str, account: SocialAccount) -> MetricsResult:
        token = self._get_token(account)
        headers = {
            "Authorization": f"Bearer {token}",
            "X-Restli-Protocol-Version": "2.0.0",
            "LinkedIn-Version": LINKEDIN_VERSION
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            try:
                # Query social engagement metrics
                url = f"{LINKEDIN_API_BASE}/rest/socialActions/{external_post_id}"
                res = await client.get(url, headers=headers)
                if res.status_code == 200:
                    data = res.json()
                    likes = data.get("likesSummary", {}).get("totalLikes", 0)
                    comments = data.get("commentsSummary", {}).get("totalComments", 0)
                    return MetricsResult(
                        likes=likes,
                        comments=comments,
                        engagement=likes + comments,
                        raw_data=data
                    )
            except Exception as e:
                logger.warning(f"Failed to fetch LinkedIn metrics for {external_post_id}: {e}")
        return MetricsResult()

