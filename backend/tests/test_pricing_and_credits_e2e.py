"""
End-to-End Verification Suite for BrandFlux 4-Tier Pricing & Resolution Credit System.
Verifies all 15 required test cases safely using mock image generation (zero real API cost, zero live social posts).
"""
import os
import sys
import uuid
from datetime import datetime, timedelta

# Ensure mock image generation is active before importing backend modules
os.environ["MOCK_IMAGE_GENERATION"] = "true"

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

TEST_DB_PATH = os.path.join(BACKEND_DIR, f"test_pricing_e2e_{uuid.uuid4().hex[:8]}.db")
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH}"
os.environ["MOCK_IMAGE_GENERATION"] = "true"

from fastapi.testclient import TestClient
from main import app
from database import engine, SessionLocal, upgrade_database_schema, Base
from models.models import (
    User,
    Brand,
    Plan,
    CreditLedger,
    DailySession,
    SessionVariant,
    Post,
    ScheduledPost,
    Notification,
    AuditLog,
)
from services.auth_service import hash_password, create_token
from services.plan_service import ensure_four_tier_plans_seeded
from services.credit_service import process_all_due_monthly_resets


def _create_test_user(db, role: str = "user", plan: str = "trial") -> tuple[User, str]:
    uid = uuid.uuid4().hex[:10]
    email = f"e2e_pricing_{role}_{uid}@test-brandflux.local"
    user = User(
        email=email,
        password_hash=hash_password("TestPass123!"),
        full_name=f"E2E {role.title()} {uid}",
        plan=plan,
        role=role,
        is_verified=True,
        is_approved=True,
        is_non_payment=False,
        welcome_sent=True,
        trial_started_at=datetime.utcnow(),
        trial_ends_at=datetime.utcnow() + timedelta(days=14),
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    brand = Brand(
        user_id=user.id,
        name=f"Company A ({uid})",
        business_name=f"Company A ({uid})",
        website_url="https://companya.example.com",
        industry="Technology",
        onboarding_complete=True,
    )
    db.add(brand)
    db.commit()
    db.refresh(brand)

    user.active_brand_id = brand.id
    db.commit()

    token = create_token(user.id)
    return user, token


def _cleanup_users(db, user_ids: list[str]):
    if not user_ids:
        return
    try:
        brands = db.query(Brand).filter(Brand.user_id.in_(user_ids)).all()
        brand_ids = [b.id for b in brands]

        sessions = db.query(DailySession).filter(DailySession.user_id.in_(user_ids)).all()
        session_ids = [s.id for s in sessions]

        if session_ids:
            db.query(SessionVariant).filter(SessionVariant.session_id.in_(session_ids)).delete(synchronize_session=False)
        db.query(DailySession).filter(DailySession.user_id.in_(user_ids)).delete(synchronize_session=False)
        if brand_ids:
            db.query(ScheduledPost).filter(ScheduledPost.brand_id.in_(brand_ids)).delete(synchronize_session=False)
            db.query(Post).filter(Post.brand_id.in_(brand_ids)).delete(synchronize_session=False)
        db.query(Post).filter(Post.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(CreditLedger).filter(CreditLedger.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(Notification).filter(Notification.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(AuditLog).filter(AuditLog.target_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(Brand).filter(Brand.user_id.in_(user_ids)).delete(synchronize_session=False)
        db.query(User).filter(User.id.in_(user_ids)).delete(synchronize_session=False)
        db.commit()
    except Exception as exc:
        db.rollback()
        print(f"[CLEANUP WARNING] {exc}")


def run_all_15_verifications():
    Base.metadata.create_all(bind=engine)
    upgrade_database_schema(engine)
    if hasattr(app.state, "limiter"):
        app.state.limiter.enabled = False
    client = TestClient(app)
    db = SessionLocal()
    created_user_ids: list[str] = []
    original_plans_snapshot = None

    try:
        ensure_four_tier_plans_seeded(db)

        # Create isolated test accounts
        admin_user, admin_token = _create_test_user(db, role="admin", plan="pro")
        basic_user, basic_token = _create_test_user(db, role="user", plan="trial")
        pro_user, pro_token = _create_test_user(db, role="user", plan="trial")
        premium_user, premium_token = _create_test_user(db, role="user", plan="trial")
        ent_user, ent_token = _create_test_user(db, role="user", plan="trial")
        created_user_ids.extend([admin_user.id, basic_user.id, pro_user.id, premium_user.id, ent_user.id])

        admin_headers = {"Authorization": f"Bearer {admin_token}"}
        basic_headers = {"Authorization": f"Bearer {basic_token}"}
        pro_headers = {"Authorization": f"Bearer {pro_token}"}
        premium_headers = {"Authorization": f"Bearer {premium_token}"}
        ent_headers = {"Authorization": f"Bearer {ent_token}"}

        # Snapshot current admin plans so Test 13/14 edits can be cleanly restored
        snap_res = client.get("/admin/plans", headers=admin_headers)
        assert snap_res.status_code == 200, f"GET /admin/plans failed: {snap_res.text}"
        original_plans_snapshot = snap_res.json()

        # Verify public /billing/plans structure
        pub_plans_res = client.get("/billing/plans")
        assert pub_plans_res.status_code == 200
        pub_plans = {p["id"]: p for p in pub_plans_res.json()}
        assert {"basic", "pro", "premium", "enterprise"}.issubset(set(pub_plans.keys())), (
            f"Expected all 4 plans in /billing/plans, got {list(pub_plans.keys())}"
        )
        assert pub_plans["basic"]["price_usd"] == 20 and pub_plans["basic"]["credits"] == 300
        assert pub_plans["pro"]["price_usd"] == 40 and pub_plans["pro"]["credits"] == 700
        assert pub_plans["premium"]["price_usd"] == 90 and pub_plans["premium"]["credits"] == 1500
        assert pub_plans["enterprise"]["is_custom_pricing"] is True

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 1: Basic subscription receives exact 300 monthly credits
        # ═══════════════════════════════════════════════════════════════════════
        r1 = client.post(
            f"/admin/users/{basic_user.id}/activate-plan",
            json={"plan_id": "basic", "reason": "E2E Test 1"},
            headers=admin_headers,
        )
        assert r1.status_code == 200, r1.text
        c_basic = client.get("/billing/credits", headers=basic_headers).json()
        assert c_basic["balance"] == 300, f"Expected Basic=300 credits, got {c_basic}"
        assert c_basic["quota"] == 300
        print("[PASS] Test 1: Basic subscription receives 300 monthly credits ($20/mo).")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 2: Pro subscription receives exact 700 monthly credits
        # ═══════════════════════════════════════════════════════════════════════
        r2 = client.post(
            f"/admin/users/{pro_user.id}/activate-plan",
            json={"plan_id": "pro", "reason": "E2E Test 2"},
            headers=admin_headers,
        )
        assert r2.status_code == 200, r2.text
        c_pro = client.get("/billing/credits", headers=pro_headers).json()
        assert c_pro["balance"] == 700, f"Expected Pro=700 credits, got {c_pro}"
        assert c_pro["quota"] == 700
        print("[PASS] Test 2: Pro subscription receives 700 monthly credits ($40/mo).")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 3: Premium subscription receives exact 1,500 monthly credits
        # ═══════════════════════════════════════════════════════════════════════
        r3 = client.post(
            f"/admin/users/{premium_user.id}/activate-plan",
            json={"plan_id": "premium", "reason": "E2E Test 3"},
            headers=admin_headers,
        )
        assert r3.status_code == 200, r3.text
        c_prem = client.get("/billing/credits", headers=premium_headers).json()
        assert c_prem["balance"] == 1500, f"Expected Premium=1500 credits, got {c_prem}"
        assert c_prem["quota"] == 1500
        print("[PASS] Test 3: Premium subscription receives 1,500 monthly credits ($90/mo).")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 4: Enterprise supports custom pricing, Contact Us inquiry & configurable limits
        # ═══════════════════════════════════════════════════════════════════════
        inq_res = client.post(
            "/billing/enterprise-inquiry",
            json={
                "contact_name": "Enterprise Buyer",
                "contact_email": "buyer@enterprise-test.local",
                "company_name": "Global Holdings",
                "expected_monthly_credits": 3500,
                "companies_needed": 4,
                "platforms_needed": ["facebook", "instagram", "linkedin", "twitter"],
                "notes": "Custom 4-company contract",
            },
        )
        assert inq_res.status_code == 200 and inq_res.json()["success"] is True

        # Fixed bank checkout without custom price must be blocked for Enterprise
        blocked_ent_pay = client.post(
            "/billing/payment-request",
            json={
                "plan_id": "enterprise",
                "billing_cycle": "monthly",
                "sender_account_name": "Test Sender",
                "transaction_reference": "TXN-ENT-BLOCK",
            },
            headers=ent_headers,
        )
        assert blocked_ent_pay.status_code == 400

        # Admin activates custom Enterprise plan for ent_user (3,500 credits, 4 companies, $250/mo)
        r4 = client.post(
            f"/admin/users/{ent_user.id}/activate-plan",
            json={
                "plan_id": "enterprise",
                "custom_price_usd": 250,
                "custom_monthly_credits": 3500,
                "custom_brands_limit": 4,
                "custom_allowed_platforms": ["facebook", "instagram", "linkedin", "twitter"],
                "enterprise_notes": "Agreed $250/mo for 3500 credits & 4 companies",
            },
            headers=admin_headers,
        )
        assert r4.status_code == 200, r4.text
        st_ent = client.get("/billing/status", headers=ent_headers).json()
        assert st_ent["credits_remaining"] == 3500
        assert st_ent["brands_limit"] == 4
        assert st_ent["price_usd"] == 250
        assert set(st_ent["allowed_platforms"]) == {"facebook", "instagram", "linkedin", "twitter"}
        print("[PASS] Test 4: Enterprise supports custom pricing, inquiries, and configurable limits.")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 5, 6, 7: Resolution-based credit deduction (1K=1, 2K=2, 4K=4)
        # ═══════════════════════════════════════════════════════════════════════
        q_res = client.post("/sessions/questions", headers=basic_headers)
        assert q_res.status_code == 200, q_res.text
        sess_id = q_res.json()["session_id"]

        # Test 5: 1K image -> deducts 1 credit (300 -> 299)
        gen_1k = client.post(
            "/sessions/generate-variants",
            json={
                "session_id": sess_id,
                "answer_1": "Product quality",
                "answer_2": "Instagram & LinkedIn",
                "answer_3": "1K resolution test",
                "selected_platforms": ["instagram", "linkedin", "facebook"],
                "resolution": "1K",
                "idempotency_key": "idem_basic_1k_001",
                "mock_test_mode": True,
            },
            headers=basic_headers,
        )
        assert gen_1k.status_code == 200, gen_1k.text
        d_1k = gen_1k.json()
        assert d_1k["credits_deducted"] == 1
        assert d_1k["resolution"] == "1K"
        assert d_1k["credits_remaining"] == 299
        print("[PASS] Test 5: Generating a 1K image deducts exact 1 credit (300 -> 299).")

        # Test 6: 2K image -> deducts 2 credits (299 -> 297)
        sess_2k = client.post("/sessions/questions", headers=basic_headers).json()["session_id"]
        gen_2k = client.post(
            "/sessions/generate-variants",
            json={
                "session_id": sess_2k,
                "answer_1": "Brand story",
                "answer_2": "Instagram",
                "answer_3": "2K resolution test",
                "selected_platforms": ["instagram", "facebook"],
                "resolution": "2K",
                "idempotency_key": "idem_basic_2k_001",
                "mock_test_mode": True,
            },
            headers=basic_headers,
        )
        assert gen_2k.status_code == 200, gen_2k.text
        d_2k = gen_2k.json()
        assert d_2k["credits_deducted"] == 2
        assert d_2k["resolution"] == "2K"
        assert d_2k["credits_remaining"] == 297
        print("[PASS] Test 6: Generating a 2K image deducts exact 2 credits (299 -> 297).")

        # Test 7: 4K image -> deducts 4 credits (297 -> 293)
        sess_4k = client.post("/sessions/questions", headers=basic_headers).json()["session_id"]
        gen_4k = client.post(
            "/sessions/generate-variants",
            json={
                "session_id": sess_4k,
                "answer_1": "Flagship launch",
                "answer_2": "LinkedIn",
                "answer_3": "4K resolution test",
                "selected_platforms": ["linkedin"],
                "resolution": "4K",
                "idempotency_key": "idem_basic_4k_001",
                "mock_test_mode": True,
            },
            headers=basic_headers,
        )
        assert gen_4k.status_code == 200, gen_4k.text
        d_4k = gen_4k.json()
        assert d_4k["credits_deducted"] == 4
        assert d_4k["resolution"] == "4K"
        assert d_4k["credits_remaining"] == 293
        print("[PASS] Test 7: Generating a 4K image deducts exact 4 credits (297 -> 293).")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 8: Basic users CANNOT access X (Twitter) or TikTok publishing/OAuth
        # ═══════════════════════════════════════════════════════════════════════
        st_basic = client.get("/billing/status", headers=basic_headers).json()
        assert set(st_basic["allowed_platforms"]) == {"facebook", "instagram", "linkedin"}
        assert "twitter" not in st_basic["allowed_platforms"]
        assert "tiktok" not in st_basic["allowed_platforms"]

        # OAuth connect blocked for X & TikTok
        assert client.get("/oauth/twitter/authorize", headers=basic_headers).status_code == 403
        assert client.get("/oauth/tiktok/authorize", headers=basic_headers).status_code == 403

        # Calendar scheduling blocked for X & TikTok, allowed for LinkedIn
        future_iso = (datetime.utcnow() + timedelta(days=2)).isoformat()
        assert client.post(
            "/calendar/posts",
            json={"platform": "twitter", "caption": "Blocked X", "scheduled_at": future_iso},
            headers=basic_headers,
        ).status_code == 403
        assert client.post(
            "/calendar/posts",
            json={"platform": "tiktok", "caption": "Blocked TikTok", "scheduled_at": future_iso},
            headers=basic_headers,
        ).status_code == 403
        ok_li_sched = client.post(
            "/calendar/posts",
            json={"platform": "linkedin", "caption": "Allowed LinkedIn", "scheduled_at": future_iso},
            headers=basic_headers,
        )
        assert ok_li_sched.status_code == 200, ok_li_sched.text

        # Studio generation requesting ONLY disallowed platforms [twitter, tiktok] -> 403 and zero credit deducted
        sess_blocked = client.post("/sessions/questions", headers=basic_headers).json()["session_id"]
        blocked_gen = client.post(
            "/sessions/generate-variants",
            json={
                "session_id": sess_blocked,
                "answer_1": "Test",
                "answer_2": "Test",
                "answer_3": "Test",
                "selected_platforms": ["twitter", "tiktok"],
                "resolution": "1K",
                "mock_test_mode": True,
            },
            headers=basic_headers,
        )
        assert blocked_gen.status_code == 403
        assert client.get("/billing/credits", headers=basic_headers).json()["balance"] == 293
        print("[PASS] Test 8: Basic users are strictly blocked from X (Twitter) and TikTok.")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 9: Pro and Premium users CAN access all 5 supported platforms
        # ═══════════════════════════════════════════════════════════════════════
        st_pro = client.get("/billing/status", headers=pro_headers).json()
        st_prem = client.get("/billing/status", headers=premium_headers).json()
        all_five = {"facebook", "instagram", "linkedin", "twitter", "tiktok"}
        assert set(st_pro["allowed_platforms"]) == all_five
        assert set(st_prem["allowed_platforms"]) == all_five

        # Pro user can schedule X and TikTok posts without 403 plan error
        pro_x_sched = client.post(
            "/calendar/posts",
            json={"platform": "twitter", "caption": "Pro X post", "scheduled_at": future_iso},
            headers=pro_headers,
        )
        pro_tt_sched = client.post(
            "/calendar/posts",
            json={"platform": "tiktok", "caption": "Pro TikTok post", "scheduled_at": future_iso},
            headers=pro_headers,
        )
        assert pro_x_sched.status_code == 200, pro_x_sched.text
        assert pro_tt_sched.status_code == 200, pro_tt_sched.text
        print("[PASS] Test 9: Pro and Premium users have full access to all 5 supported platforms.")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 10: Users cannot register multiple active companies on Basic/Pro/Premium
        # ═══════════════════════════════════════════════════════════════════════
        for hdrs, label in [(basic_headers, "Basic"), (pro_headers, "Pro"), (premium_headers, "Premium")]:
            dup_brand = client.post(
                "/brand/add",
                json={"name": "Second Simultaneous Company", "website_url": "https://second.example.com"},
                headers=hdrs,
            )
            assert dup_brand.status_code == 403, f"{label} should block 2nd simultaneous company, got {dup_brand.text}"

        # Enterprise user configured with custom_brands_limit=4 CAN add a 2nd simultaneous company
        ent_second = client.post(
            "/brand/add",
            json={"name": "Enterprise Subsidiary B", "website_url": "https://sub-b.example.com"},
            headers=ent_headers,
        )
        assert ent_second.status_code == 200, ent_second.text
        print("[PASS] Test 10: Basic, Pro, and Premium block multiple active companies; Enterprise honors custom limit.")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 11: Users can remove or replace their existing company WITHOUT losing or resetting credits
        # ═══════════════════════════════════════════════════════════════════════
        # Basic user currently has 293 credits and 1 active company (Company A)
        brands_before = client.get("/brand/list", headers=basic_headers).json()
        assert brands_before["total_brands"] == 1
        company_a_id = brands_before["brands"][0]["id"]

        # Flow A: Direct atomic replace (Company A -> Company B)
        rep_res = client.post(
            "/brand/replace",
            json={
                "name": "Company B Innovations",
                "website_url": "https://companyb.example.com",
                "brand_kit": {"business_name": "Company B Innovations", "primary_color": "#FF5500"},
            },
            headers=basic_headers,
        )
        assert rep_res.status_code == 200, rep_res.text
        brands_after_rep = client.get("/brand/list", headers=basic_headers).json()
        assert brands_after_rep["total_brands"] == 1
        assert brands_after_rep["brands"][0]["name"] == "Company B Innovations"
        assert brands_after_rep["brands"][0]["website_url"] == "https://companyb.example.com"

        # Verify credits remained EXACTLY 293 (not reset to 300, not decremented)
        bal_after_rep = client.get("/billing/credits", headers=basic_headers).json()["balance"]
        assert bal_after_rep == 293, f"Expected 293 credits after company replace, got {bal_after_rep}"

        # Flow B: Delete Company B -> 0 active companies -> Register Company C -> still 293 credits
        company_b_id = brands_after_rep["brands"][0]["id"]
        del_res = client.delete(f"/brand/{company_b_id}", headers=basic_headers)
        assert del_res.status_code == 200, del_res.text
        brands_zero = client.get("/brand/list", headers=basic_headers).json()
        assert brands_zero["total_brands"] == 0 and brands_zero["can_add_brand"] is True

        add_c_res = client.post(
            "/brand/add",
            json={"name": "Company C Labs", "website_url": "https://companyc.example.com"},
            headers=basic_headers,
        )
        assert add_c_res.status_code == 200, add_c_res.text
        brands_after_c = client.get("/brand/list", headers=basic_headers).json()
        assert brands_after_c["total_brands"] == 1
        assert brands_after_c["brands"][0]["id"] != company_b_id
        bal_after_c = client.get("/billing/credits", headers=basic_headers).json()["balance"]
        assert bal_after_c == 293, f"Expected 293 credits after remove+re-add company, got {bal_after_c}"
        print("[PASS] Test 11: Company removal and replacement preserve exact remaining subscription credits (293).")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 12: Monthly credit reset expires unused credits and allocates fresh monthly quota
        # ═══════════════════════════════════════════════════════════════════════
        # Backdate basic_user's billing period so current_period_end is in the past
        db.expire_all()
        u_basic_db = db.query(User).filter(User.id == basic_user.id).first()
        u_basic_db.subscription_started_at = datetime.utcnow() - timedelta(days=32)
        u_basic_db.current_period_start = datetime.utcnow() - timedelta(days=32)
        u_basic_db.current_period_end = datetime.utcnow() - timedelta(days=1)
        db.commit()

        # Trigger background batch reset job (also verified via GET /billing/credits)
        reset_count = process_all_due_monthly_resets(db)
        assert reset_count >= 1

        cred_after_reset = client.get("/billing/credits", headers=basic_headers).json()
        # 293 unused credits MUST expire (NOT accumulate to 593!), resetting cleanly to 300!
        assert cred_after_reset["balance"] == 300, (
            f"Expected fresh 300 credits with zero rollover, got {cred_after_reset}"
        )
        reasons = [h["reason"] for h in cred_after_reset["history"]]
        assert "monthly_expiry" in reasons, f"Expected monthly_expiry in ledger history, got {reasons}"
        assert "monthly_grant" in reasons, f"Expected monthly_grant in ledger history, got {reasons}"

        # Calling again in the same active period must NOT reset again after spending 2 credits
        sess_post_reset = client.post("/sessions/questions", headers=basic_headers).json()["session_id"]
        client.post(
            "/sessions/generate-variants",
            json={
                "session_id": sess_post_reset,
                "answer_1": "Post-reset check",
                "answer_2": "Instagram",
                "answer_3": "2K check",
                "selected_platforms": ["instagram"],
                "resolution": "2K",
                "mock_test_mode": True,
            },
            headers=basic_headers,
        )
        assert client.get("/billing/credits", headers=basic_headers).json()["balance"] == 298
        print("[PASS] Test 12: Monthly billing cycle resets credits to 300 and expires unused prior-month credits.")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 13 & 14: Admin edits pricing, credits, and platforms -> reflected across app
        # ═══════════════════════════════════════════════════════════════════════
        edited_config = {
            k: dict(v) for k, v in original_plans_snapshot.items()
        }
        edited_config["basic"] = {
            **edited_config["basic"],
            "price": 25,
            "price_usd": 25,
            "credits": 350,
            "allowed_platforms": ["facebook", "instagram", "linkedin", "tiktok"],
            "features": ["350 Monthly Credits (Admin Updated)", "TikTok Temporarily Unlocked on Basic"],
        }
        upd_res = client.put("/admin/plans", json=edited_config, headers=admin_headers)
        assert upd_res.status_code == 200, upd_res.text

        # Check public /billing/plans and user /billing/status reflect admin update immediately
        live_plans = {p["id"]: p for p in client.get("/billing/plans").json()}
        assert live_plans["basic"]["price_usd"] == 25
        assert live_plans["basic"]["credits"] == 350
        assert "tiktok" in live_plans["basic"]["allowed_platforms"]
        assert "350 Monthly Credits (Admin Updated)" in live_plans["basic"]["features"]

        live_basic_status = client.get("/billing/status", headers=basic_headers).json()
        assert live_basic_status["price_usd"] == 25
        assert live_basic_status["monthly_credits"] == 350
        assert "tiktok" in live_basic_status["allowed_platforms"]

        # Restore original seeded plans immediately and verify restoration
        restore_res = client.put("/admin/plans", json=original_plans_snapshot, headers=admin_headers)
        assert restore_res.status_code == 200, restore_res.text
        original_plans_snapshot = None
        restored_plans = {p["id"]: p for p in client.get("/billing/plans").json()}
        assert restored_plans["basic"]["price_usd"] == 20 and restored_plans["basic"]["credits"] == 300
        print("[PASS] Test 13 & 14: Admin pricing, credits, and platform updates persist & reflect dynamically.")

        # ═══════════════════════════════════════════════════════════════════════
        # TEST 15: Security, Insufficient Balance, Idempotency & Anti-Tampering
        # ═══════════════════════════════════════════════════════════════════════
        # 15a: Non-admin user cannot mutate plans or activate plans or edit Enterprise config
        assert client.put("/admin/plans", json={}, headers=basic_headers).status_code == 403
        assert client.post(
            f"/admin/users/{basic_user.id}/activate-plan",
            json={"plan_id": "premium"},
            headers=basic_headers,
        ).status_code == 403
        assert client.put(
            f"/admin/users/{basic_user.id}/enterprise-config",
            json={"custom_monthly_credits": 99999},
            headers=basic_headers,
        ).status_code == 403

        # 15b: Invalid / tampered resolution strings rejected with 400
        sess_sec = client.post("/sessions/questions", headers=basic_headers).json()["session_id"]
        for bad_res in ["0K", "-4K", "8K", "free"]:
            bad_r = client.post(
                "/sessions/generate-variants",
                json={
                    "session_id": sess_sec,
                    "answer_1": "Tamper",
                    "answer_2": "Instagram",
                    "answer_3": "Tamper",
                    "selected_platforms": ["instagram"],
                    "resolution": bad_res,
                    "mock_test_mode": True,
                },
                headers=basic_headers,
            )
            assert bad_r.status_code == 400, f"Expected 400 for resolution={bad_res}, got {bad_r.status_code}"

        # 15c: Idempotency key prevents duplicate credit deductions on retry
        bal_before_idem = client.get("/billing/credits", headers=pro_headers).json()["balance"]
        sess_idem = client.post("/sessions/questions", headers=pro_headers).json()["session_id"]
        idem_payload = {
            "session_id": sess_idem,
            "answer_1": "Retry safety",
            "answer_2": "LinkedIn",
            "answer_3": "4K idempotency test",
            "selected_platforms": ["linkedin"],
            "resolution": "4K",
            "idempotency_key": "idem_pro_retry_safe_999",
            "mock_test_mode": True,
        }
        first_call = client.post("/sessions/generate-variants", json=idem_payload, headers=pro_headers)
        second_call = client.post("/sessions/generate-variants", json=idem_payload, headers=pro_headers)
        assert first_call.status_code == 200 and second_call.status_code == 200
        bal_after_idem = client.get("/billing/credits", headers=pro_headers).json()["balance"]
        assert bal_after_idem == bal_before_idem - 4, (
            f"Expected single 4-credit deduction ({bal_before_idem - 4}), got {bal_after_idem}"
        )

        # 15d: Insufficient balance blocks 4K generation when user has only 2 credits left
        low_user, low_token = _create_test_user(db, role="user", plan="basic")
        created_user_ids.append(low_user.id)
        low_headers = {"Authorization": f"Bearer {low_token}"}
        # Set low_user balance to exactly 2 credits
        db.query(CreditLedger).filter(CreditLedger.user_id == low_user.id).delete()
        u_low_db = db.query(User).filter(User.id == low_user.id).first()
        u_low_db.subscription_started_at = datetime.utcnow()
        u_low_db.current_period_start = datetime.utcnow()
        u_low_db.current_period_end = datetime.utcnow() + timedelta(days=30)
        db.add(CreditLedger(user_id=low_user.id, delta=2.0, reason="test_seed_2_credits", reference_id=f"seed_{low_user.id}"))
        db.commit()

        assert client.get("/billing/credits", headers=low_headers).json()["balance"] == 2
        sess_low = client.post("/sessions/questions", headers=low_headers).json()["session_id"]

        # 4K costs 4 credits -> MUST fail with 402 and leave 2 credits untouched!
        insufficient_4k = client.post(
            "/sessions/generate-variants",
            json={
                "session_id": sess_low,
                "answer_1": "Test",
                "answer_2": "Instagram",
                "answer_3": "4K over balance",
                "selected_platforms": ["instagram"],
                "resolution": "4K",
                "mock_test_mode": True,
            },
            headers=low_headers,
        )
        assert insufficient_4k.status_code == 402, insufficient_4k.text
        assert client.get("/billing/credits", headers=low_headers).json()["balance"] == 2

        # 2K costs 2 credits -> succeeds -> balance becomes 0 -> next 1K fails with 402!
        exact_2k = client.post(
            "/sessions/generate-variants",
            json={
                "session_id": sess_low,
                "answer_1": "Test",
                "answer_2": "Instagram",
                "answer_3": "2K exact balance",
                "selected_platforms": ["instagram"],
                "resolution": "2K",
                "mock_test_mode": True,
            },
            headers=low_headers,
        )
        assert exact_2k.status_code == 200, exact_2k.text
        assert client.get("/billing/credits", headers=low_headers).json()["balance"] == 0

        assert client.post("/sessions/questions", headers=low_headers).status_code == 402
        zero_1k = client.post(
            "/sessions/generate-variants",
            json={
                "session_id": sess_low,
                "answer_1": "Test",
                "answer_2": "Instagram",
                "answer_3": "Zero balance block",
                "selected_platforms": ["instagram"],
                "resolution": "1K",
                "mock_test_mode": True,
            },
            headers=low_headers,
        )
        assert zero_1k.status_code == 402, zero_1k.text
        print("[PASS] Test 15: Insufficient balance (402), tampered inputs (400), idempotency, and RBAC (403) verified.")
        print("\nALL 15 PRICING & CREDIT SYSTEM VERIFICATIONS PASSED SUCCESSFULLY!")

    finally:
        if original_plans_snapshot is not None:
            try:
                from services.admin_service import update_plans_config
                admin_obj = db.query(User).filter(User.role == "admin").first()
                if admin_obj:
                    update_plans_config(db, admin_obj, original_plans_snapshot)
            except Exception:
                pass
        _cleanup_users(db, created_user_ids)
        db.close()
        try:
            engine.dispose()
            for suffix in ("", "-wal", "-shm"):
                p = TEST_DB_PATH + suffix
                if os.path.exists(p):
                    os.remove(p)
        except Exception:
            pass


def test_pricing_and_credits_all_15_requirements():
    run_all_15_verifications()


if __name__ == "__main__":
    run_all_15_verifications()
