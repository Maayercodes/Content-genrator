import os
from typing import Optional
from config import USE_SOCIAL_AGGREGATOR
from models.models import SocialAccount
from services.publishing.base import PlatformPublisher, MockPlatformPublisher
from services.publishing.meta_adapter import MetaPublisher
from services.publishing.linkedin_adapter import LinkedInPublisher
from services.publishing.tiktok_adapter import TikTokPublisher
from services.publishing.x_adapter import XPublisher
from services.publishing.aggregator_adapter import AyrshareAggregatorPublisher


def get_publisher(platform: str, account: Optional[SocialAccount] = None) -> PlatformPublisher:
    """
    Factory function resolving publisher adapter based on target platform and feature flags.
    Uses isolated MockPlatformPublisher when account is flagged as a safe mock test account.
    Swaps in Ayrshare aggregator if USE_SOCIAL_AGGREGATOR=true.
    """
    if account is not None:
        meta = account.metadata_json if isinstance(account.metadata_json, dict) else {}
        if meta.get("is_mock_test") or account.access_token_encrypted == "mock_test_token":
            return MockPlatformPublisher()

    if os.getenv("MOCK_PUBLISHING_MODE", "false").lower() in ("true", "1", "yes"):
        return MockPlatformPublisher()

    if USE_SOCIAL_AGGREGATOR:
        return AyrshareAggregatorPublisher()

    plat = platform.lower()
    if "linkedin" in plat:
        return LinkedInPublisher()
    
    if "tiktok" in plat:
        return TikTokPublisher()

    if plat in ("twitter", "x"):
        return XPublisher()

    # Meta covers Instagram and Facebook
    return MetaPublisher()

