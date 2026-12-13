import os
import sys
import asyncio
import httpx
from unittest.mock import MagicMock, AsyncMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models.models import SocialAccount
from services.publishing.linkedin_adapter import LinkedInPublisher
from services.encryption import encrypt_token


async def run_tests():
    print("==================================================")
    print("TESTING LINKEDIN COMPANY PAGE IMAGE UPLOAD")
    print("==================================================")

    mock_account = MagicMock(spec=SocialAccount)
    mock_account.id = "test-account-uuid"
    mock_account.account_id = "10482910"
    mock_account.account_name = "TNT Innovations"
    mock_account.access_token_encrypted = encrypt_token("mock-linkedin-access-token-12345")
    mock_account.metadata_json = {
        "is_organization": True,
        "org_urn": "urn:li:organization:10482910",
        "name": "TNT Innovations"
    }

    publisher = LinkedInPublisher()

    # -----------------------------------------------------------
    # Test 1: Successful Single Image Upload to Company Page
    # -----------------------------------------------------------
    print("\n[Test 1] Single Image Upload to LinkedIn Company Page:")
    
    dummy_img_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "test_creative_temp.png")
    with open(dummy_img_path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDRtestimagecontent")

    calls = {"init": False, "put": False, "post": False}

    async def mock_post(url, *args, **kwargs):
        if "action=initializeUpload" in str(url):
            calls["init"] = True
            req = kwargs.get("json", {})
            owner = req.get("initializeUploadRequest", {}).get("owner")
            print(f" -> Mocked /rest/images initializeUpload called for owner: {owner}")
            assert owner == "urn:li:organization:10482910", f"Unexpected owner: {owner}"
            return httpx.Response(
                200,
                json={
                    "value": {
                        "uploadUrl": "https://www.linkedin.com/dms-uploads/test-image-upload",
                        "image": "urn:li:image:D4D10AQFtestimage123",
                        "uploadUrlExpiresAt": 1795767761000
                    }
                }
            )
        elif "/rest/posts" in str(url):
            calls["post"] = True
            payload = kwargs.get("json", {})
            author = payload.get("author")
            media_id = payload.get("content", {}).get("media", {}).get("id")
            caption = payload.get("commentary")
            print(f" -> Mocked /rest/posts called: author={author}, media_id={media_id}")
            assert author == "urn:li:organization:10482910", f"Unexpected author: {author}"
            assert media_id == "urn:li:image:D4D10AQFtestimage123", f"Unexpected media_id: {media_id}"
            assert "Exciting new AI features" in caption
            return httpx.Response(
                201,
                headers={"x-restli-id": "urn:li:share:7123456789012345678"},
                json={"id": "urn:li:share:7123456789012345678"}
            )
        return httpx.Response(404)

    async def mock_put(url, *args, **kwargs):
        calls["put"] = True
        content = kwargs.get("content", b"")
        print(f" -> Mocked PUT to uploadUrl: received {len(content)} bytes")
        assert len(content) > 0, "No image bytes sent in PUT"
        return httpx.Response(201)

    with patch("httpx.AsyncClient.post", side_effect=mock_post), \
         patch("httpx.AsyncClient.put", side_effect=mock_put):
        result = await publisher.publish_image(
            image_url=dummy_img_path,
            caption="Exciting new AI features live on Brandflux! #SaaS #AI",
            account=mock_account
        )

    print(f" -> Result Success: {result.success}")
    print(f" -> Result Status: {result.status}")
    print(f" -> Result Post ID: {result.external_post_id}")
    print(f" -> Result Permalink: {result.permalink}")

    assert result.success is True, "Expected success to be True"
    assert result.status == "Published", "Expected status to be Published"
    assert result.external_post_id == "urn:li:share:7123456789012345678"
    assert calls["init"] and calls["put"] and calls["post"], "Expected all 3 stages (init, put, post) to be called"
    print(" ✓ TEST 1 PASSED: Single image upload to company page verified successfully!")

    # -----------------------------------------------------------
    # Test 2: Multi-Image Carousel Upload to Company Page
    # -----------------------------------------------------------
    print("\n[Test 2] Multi-Image Carousel Upload to LinkedIn Company Page:")
    carousel_calls = {"init_count": 0, "put_count": 0, "post": False}

    async def mock_carousel_post(url, *args, **kwargs):
        if "action=initializeUpload" in str(url):
            carousel_calls["init_count"] += 1
            idx = carousel_calls["init_count"]
            return httpx.Response(
                200,
                json={"value": {"uploadUrl": f"https://upload.linkedin.com/{idx}", "image": f"urn:li:image:slide{idx}"}}
            )
        elif "/rest/posts" in str(url):
            carousel_calls["post"] = True
            payload = kwargs.get("json", {})
            author = payload.get("author")
            images = payload.get("content", {}).get("multiImage", {}).get("images", [])
            print(f" -> Mocked /rest/posts multiImage called: author={author}, {len(images)} slides")
            assert author == "urn:li:organization:10482910"
            assert len(images) == 2
            return httpx.Response(201, headers={"x-restli-id": "urn:li:share:carousel999"})
        return httpx.Response(404)

    async def mock_carousel_put(url, *args, **kwargs):
        carousel_calls["put_count"] += 1
        return httpx.Response(201)

    with patch("httpx.AsyncClient.post", side_effect=mock_carousel_post), \
         patch("httpx.AsyncClient.put", side_effect=mock_carousel_put):
        c_result = await publisher.publish_carousel(
            image_urls=[dummy_img_path, dummy_img_path],
            caption="Multi-image carousel test for company page",
            account=mock_account
        )

    print(f" -> Carousel Result Success: {c_result.success}")
    print(f" -> Carousel Post ID: {c_result.external_post_id}")
    assert c_result.success is True
    assert carousel_calls["init_count"] == 2
    assert carousel_calls["put_count"] == 2
    assert carousel_calls["post"] is True
    print(" ✓ TEST 2 PASSED: Multi-image carousel upload verified successfully!")

    # -----------------------------------------------------------
    # Test 3: Single Image Upload to Personal Profile (urn:li:person)
    # -----------------------------------------------------------
    print("\n[Test 3] Single Image Upload to LinkedIn Personal Profile:")
    personal_acc = MagicMock(spec=SocialAccount)
    personal_acc.account_id = "FxzvS16hOL"
    personal_acc.account_name = "Minhaj Asghar"
    personal_acc.access_token_encrypted = encrypt_token("mock-token")
    personal_acc.metadata_json = {"is_organization": False, "name": "Minhaj Asghar"}

    person_calls = {"init": False, "put": False, "post": False}

    async def mock_person_post(url, *args, **kwargs):
        if "action=initializeUpload" in str(url):
            person_calls["init"] = True
            owner = kwargs.get("json", {}).get("initializeUploadRequest", {}).get("owner")
            assert owner == "urn:li:person:FxzvS16hOL", f"Expected person URN, got {owner}"
            return httpx.Response(200, json={"value": {"uploadUrl": "https://upload.linkedin.com/p1", "image": "urn:li:image:person1"}})
        elif "/rest/posts" in str(url):
            person_calls["post"] = True
            author = kwargs.get("json", {}).get("author")
            assert author == "urn:li:person:FxzvS16hOL", f"Expected person author, got {author}"
            return httpx.Response(201, headers={"x-restli-id": "urn:li:share:personpost123"})
        return httpx.Response(404)

    async def mock_person_put(url, *args, **kwargs):
        person_calls["put"] = True
        return httpx.Response(201)

    with patch("httpx.AsyncClient.post", side_effect=mock_person_post), \
         patch("httpx.AsyncClient.put", side_effect=mock_person_put):
        p_res = await publisher.publish_image(
            image_url=dummy_img_path,
            caption="Personal profile thought leadership post",
            account=personal_acc
        )

    assert p_res.success is True
    assert p_res.external_post_id == "urn:li:share:personpost123"
    assert person_calls["init"] and person_calls["put"] and person_calls["post"]
    print(" ✓ TEST 3 PASSED: Personal profile image upload verified!")

    # -----------------------------------------------------------
    # Test 4: Guard against Company Page missing numeric ID
    # -----------------------------------------------------------
    print("\n[Test 4] Guard against Company Page missing numeric ID:")
    broken_org_acc = MagicMock(spec=SocialAccount)
    broken_org_acc.account_id = "li_unlinked"
    broken_org_acc.account_name = "My Company"
    broken_org_acc.access_token_encrypted = encrypt_token("mock-token")
    broken_org_acc.metadata_json = {"is_organization": True, "name": "My Company"}

    guard_res = await publisher.publish_image(
        image_url=dummy_img_path,
        caption="Guard test",
        account=broken_org_acc
    )
    print(f" -> Guard Result Success: {guard_res.success}")
    print(f" -> Guard Error Code: {guard_res.error_code}")
    assert guard_res.success is False
    assert guard_res.error_code == "MISSING_ORGANIZATION_ID"
    print(" ✓ TEST 4 PASSED: Missing organization ID safety guard verified!")

    # Cleanup temp image
    if os.path.exists(dummy_img_path):
        os.remove(dummy_img_path)

    print("\n==================================================")
    print("ALL 4 TESTS PASSED SUCCESSFULLY! 🚀")
    print("==================================================")

if __name__ == "__main__":
    asyncio.run(run_tests())
