from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
import uuid
from models.models import SocialAccount


@dataclass
class PublishResult:
    success: bool
    status: str  # "Published", "Publishing", "Failed", "needs_reconnect"
    external_post_id: Optional[str] = None
    permalink: Optional[str] = None
    error: Optional[str] = None
    error_code: Optional[str] = None
    http_status: Optional[int] = None
    duration_ms: Optional[int] = None
    sanitized_payload: Optional[Dict[str, Any]] = None
    raw_response: Optional[Dict[str, Any]] = None

    @property
    def needs_reconnect(self) -> bool:
        return self.status == "needs_reconnect"


@dataclass
class MetricsResult:
    impressions: int = 0
    reach: int = 0
    engagement: int = 0
    likes: int = 0
    comments: int = 0
    shares: int = 0
    clicks: int = 0
    raw_data: Dict[str, Any] = field(default_factory=dict)


class PlatformPublisher(ABC):
    """Abstract interface defining social publishing and metrics operations."""

    @abstractmethod
    async def publish_text(self, text: str, account: SocialAccount) -> PublishResult:
        """Publish a pure text update."""
        pass

    @abstractmethod
    async def publish_image(self, image_url: str, caption: str, account: SocialAccount) -> PublishResult:
        """Publish an image with caption."""
        pass

    async def publish_carousel(self, image_urls: List[str], caption: str, account: SocialAccount) -> PublishResult:
        """Publish a multi-slide carousel post. Defaults to publishing primary image if platform lacks multi-image API."""
        if not image_urls:
            return await self.publish_text(caption, account)
        return await self.publish_image(image_urls[0], caption, account)

    @abstractmethod
    async def publish_story(self, media_url: str, account: SocialAccount) -> PublishResult:
        """Publish an ephemeral vertical story."""
        pass

    @abstractmethod
    async def get_metrics(self, external_post_id: str, account: SocialAccount) -> MetricsResult:
        """Retrieve real-time post performance metrics."""
        pass


class MockPlatformPublisher(PlatformPublisher):
    """
    Safe, isolated Mock Publisher for automated testing of scheduled and immediate publishing.
    Only used when a SocialAccount is explicitly marked with metadata_json.is_mock_test = True
    or access_token_encrypted == 'mock_test_token'. Never touches real live social accounts.
    """

    def _check_simulated_failure(self, account: SocialAccount) -> Optional[PublishResult]:
        meta = account.metadata_json if isinstance(account.metadata_json, dict) else {}
        if meta.get("simulate_failure"):
            err_msg = meta.get("failure_message") or f"Simulated {account.platform} API publishing error"
            return PublishResult(
                success=False,
                status="Failed",
                error=err_msg,
                error_code="SIMULATED_API_FAILURE",
                http_status=500,
                duration_ms=12,
                sanitized_payload={"mock": True, "platform": account.platform, "simulated_failure": True},
                raw_response={"error": err_msg}
            )
        return None

    async def publish_text(self, text: str, account: SocialAccount) -> PublishResult:
        fail_res = self._check_simulated_failure(account)
        if fail_res:
            return fail_res
        ext_id = f"mock_{account.platform}_{uuid.uuid4().hex[:10]}"
        return PublishResult(
            success=True,
            status="Published",
            external_post_id=ext_id,
            permalink=f"https://mock.{account.platform}.com/posts/{ext_id}",
            http_status=200,
            duration_ms=15,
            sanitized_payload={"mock": True, "type": "text", "platform": account.platform, "caption_length": len(text or "")},
            raw_response={"id": ext_id, "status": "published_mock"}
        )

    async def publish_image(self, image_url: str, caption: str, account: SocialAccount) -> PublishResult:
        fail_res = self._check_simulated_failure(account)
        if fail_res:
            return fail_res
        ext_id = f"mock_{account.platform}_{uuid.uuid4().hex[:10]}"
        return PublishResult(
            success=True,
            status="Published",
            external_post_id=ext_id,
            permalink=f"https://mock.{account.platform}.com/posts/{ext_id}",
            http_status=200,
            duration_ms=20,
            sanitized_payload={"mock": True, "type": "single_image", "platform": account.platform, "image_url": image_url, "caption_length": len(caption or "")},
            raw_response={"id": ext_id, "image_url": image_url, "status": "published_mock"}
        )

    async def publish_carousel(self, image_urls: List[str], caption: str, account: SocialAccount) -> PublishResult:
        fail_res = self._check_simulated_failure(account)
        if fail_res:
            return fail_res
        ext_id = f"mock_carousel_{account.platform}_{uuid.uuid4().hex[:10]}"
        return PublishResult(
            success=True,
            status="Published",
            external_post_id=ext_id,
            permalink=f"https://mock.{account.platform}.com/carousel/{ext_id}",
            http_status=200,
            duration_ms=25,
            sanitized_payload={
                "mock": True,
                "type": "carousel",
                "platform": account.platform,
                "slide_count": len(image_urls),
                "image_urls": image_urls,
                "caption_length": len(caption or "")
            },
            raw_response={"id": ext_id, "slide_count": len(image_urls), "slides": image_urls, "status": "published_mock_carousel"}
        )

    async def publish_story(self, media_url: str, account: SocialAccount) -> PublishResult:
        fail_res = self._check_simulated_failure(account)
        if fail_res:
            return fail_res
        ext_id = f"mock_story_{account.platform}_{uuid.uuid4().hex[:10]}"
        return PublishResult(
            success=True,
            status="Published",
            external_post_id=ext_id,
            permalink=f"https://mock.{account.platform}.com/stories/{ext_id}",
            http_status=200,
            duration_ms=18,
            sanitized_payload={"mock": True, "type": "story", "platform": account.platform, "media_url": media_url},
            raw_response={"id": ext_id, "status": "published_mock_story"}
        )

    async def get_metrics(self, external_post_id: str, account: SocialAccount) -> MetricsResult:
        return MetricsResult(impressions=100, reach=85, engagement=12, likes=10, comments=2, shares=0)

