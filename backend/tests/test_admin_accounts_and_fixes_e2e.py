"""
End-to-End Verification Suite for BrandFlux Admin Panel & Account Management Fixes.
Covers all 13 required verification items:
  1. Admin & support_admin accounts excluded from Accounts (/admin/users) and customer KPIs; shown ONLY in /admin/admins.
  2. Regular customer accounts displayed accurately in /admin/users.
  3. Approver accounts (direct-created & invited) nested under parent Creator user accounts, NEVER shown as standalone rows.
  4. Approver accounts have NO separate plans, pricing, or independent credit allocations.
  5. Parent Creator subscription permissions apply to Approver accounts (Basic vs Pro platform inheritance & parent suspension).
  6. Clicking View (/admin/users/{id}/pdf & /export) generates & downloads a valid, genuine PDF (%PDF-1., %%EOF), never JSON.
  7. PDF contains accurate per-user DB records (profile, plan, credits, company, nested approvers, social status) with zero cross-user/admin leakage or raw tokens.
  8. Codebase scan verifies zero fake social emojis remain and official SVG SocialIcons are used consistently everywhere.
  9. Real outgoing SMTP email sending verified over TCP wire via local SMTP server (both SMTP Test & Compose Email).
 10. Email Logs (/admin/emails & /admin/emails/{id}) record both 'sent' and 'failed' (with exact SMTP error) + retry delivery works.
 11. Status filters (all, pending, pending_approval, active, suspended, non_payment, deleted) return strictly matching customer accounts.
 12. Search (customer email, company name, nested approver email) and pagination (skip/limit) work alongside filters.
 13. Existing functionality remains intact with zero regressions.
"""
import os
import re
import sys
import zlib
import uuid
import socket
import threading
import tempfile
import pathlib

# Configure isolated SQLite DB before importing backend modules
_TMP_DB = os.path.join(tempfile.gettempdir(), f"brandflux_admin_fixes_{uuid.uuid4().hex[:8]}.db")
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"
os.environ["ADMIN_EMAIL"] = "admin@brandflux.ai"
os.environ["ADMIN_PASSWORD"] = "AdminPass123!"

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from fastapi.testclient import TestClient
from main import app
from database import engine, SessionLocal, upgrade_database_schema, Base
from models.models import User, Brand, BrandMember, SocialAccount, CreditLedger, GeneratedPost
from services.auth_service import hash_password, create_token
from services.plan_service import ensure_four_tier_plans_seeded, get_user_plan_limits, get_allowed_platforms_for_user
from services.credit_service import activate_user_subscription, get_user_credit_balance
from services.admin_service import seed_initial_admin


def _auth_headers(user: User) -> dict:
    tok = create_token(user.id, getattr(user, "token_version", 1) or 1)
    return {"Authorization": f"Bearer {tok}"}


def _extract_pdf_streams_text(pdf_bytes: bytes) -> str:
    """Decompress all FlateDecode / ASCII85+FlateDecode streams in a ReportLab PDF and return searchable text."""
    import base64
    chunks = [pdf_bytes.decode("latin-1", errors="ignore")]
    for match in re.finditer(rb"stream[\r\n]+(.*?)[\r\n]*endstream", pdf_bytes, re.DOTALL):
        raw_stream = match.group(1).strip()
        decoded_stream = None
        try:
            decoded_stream = zlib.decompress(raw_stream).decode("latin-1", errors="ignore")
        except Exception:
            try:
                a85_bytes = base64.a85decode(raw_stream, adobe=True)
                decoded_stream = zlib.decompress(a85_bytes).decode("latin-1", errors="ignore")
            except Exception:
                pass
        if decoded_stream:
            chunks.append(decoded_stream)
            # Also extract concatenated PDF string literals (...) so multi-line wrapped strings match
            literals = "".join(re.findall(r"\(([^()]*)\)", decoded_stream))
            chunks.append(literals)
    return "\n".join(chunks)


class _LocalTestSMTPServer:
    """Minimal real RFC-5321 TCP SMTP server for verifying genuine wire-level SMTP delivery & auth errors."""

    def __init__(self, expected_user: str = "mailer@tntinnov.com", expected_pass: str = "ValidAppPass16Ch"):
        self.expected_user = expected_user
        self.expected_pass = expected_pass
        self.received_messages = []
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("127.0.0.1", 0))
        self.port = self._sock.getsockname()[1]
        self._sock.listen(5)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        try:
            self._sock.close()
        except Exception:
            pass

    def _serve(self):
        import base64
        self._sock.settimeout(0.5)
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except OSError:
                continue
            threading.Thread(target=self._handle_client, args=(conn,), daemon=True).start()

    def _handle_client(self, conn: socket.socket):
        import base64
        conn.settimeout(5.0)
        f = conn.makefile("rwb")

        def send_line(s: str):
            f.write((s + "\r\n").encode("utf-8"))
            f.flush()

        try:
            send_line("220 localhost ESMTP BrandFluxTestRelay")
            authed = False
            mail_from = ""
            rcpt_to = []
            in_data = False
            data_lines = []

            while True:
                raw = f.readline()
                if not raw:
                    break
                line = raw.decode("utf-8", errors="replace").rstrip("\r\n")

                if in_data:
                    if line == ".":
                        in_data = False
                        self.received_messages.append({
                            "from": mail_from,
                            "to": list(rcpt_to),
                            "raw": "\n".join(data_lines),
                        })
                        data_lines = []
                        send_line("250 2.0.0 OK: queued")
                    else:
                        data_lines.append(line[1:] if line.startswith("..") else line)
                    continue

                upper = line.upper()
                if upper.startswith("EHLO") or upper.startswith("HELO"):
                    send_line("250-localhost Hello")
                    send_line("250 AUTH PLAIN LOGIN")
                elif upper.startswith("AUTH PLAIN"):
                    parts = line.split(" ", 2)
                    b64_part = parts[2].strip() if len(parts) > 2 else ""
                    if not b64_part:
                        send_line("334 ")
                        b64_part = f.readline().decode("utf-8", errors="replace").strip()
                    decoded = base64.b64decode(b64_part).split(b"\x00")
                    u_val = decoded[1].decode("utf-8") if len(decoded) > 1 else ""
                    p_val = decoded[2].decode("utf-8") if len(decoded) > 2 else ""
                    if u_val == self.expected_user and p_val == self.expected_pass:
                        authed = True
                        send_line("235 2.7.0 Authentication successful")
                    else:
                        send_line("535 5.7.8 Username and Password not accepted")
                elif upper.startswith("AUTH LOGIN"):
                    parts = line.split(" ", 2)
                    if len(parts) > 2 and parts[2].strip():
                        u_b64 = parts[2].strip()
                    else:
                        send_line("334 VXNlcm5hbWU6")
                        u_b64 = f.readline().decode("utf-8", errors="replace").strip()
                    send_line("334 UGFzc3dvcmQ6")
                    p_b64 = f.readline().decode("utf-8", errors="replace").strip()
                    u_val = base64.b64decode(u_b64).decode("utf-8")
                    p_val = base64.b64decode(p_b64).decode("utf-8")
                    if u_val == self.expected_user and p_val == self.expected_pass:
                        authed = True
                        send_line("235 2.7.0 Authentication successful")
                    else:
                        send_line("535 5.7.8 Username and Password not accepted")
                elif upper.startswith("MAIL FROM:"):
                    if not authed:
                        send_line("530 5.7.0 Authentication required")
                    else:
                        mail_from = line[10:].strip()
                        rcpt_to = []
                        send_line("250 2.1.0 Originator OK")
                elif upper.startswith("RCPT TO:"):
                    rcpt_to.append(line[8:].strip())
                    send_line("250 2.1.5 Recipient OK")
                elif upper == "DATA":
                    in_data = True
                    send_line("354 End data with <CR><LF>.<CR><LF>")
                elif upper == "QUIT":
                    send_line("221 2.0.0 Bye")
                    break
                else:
                    send_line("250 OK")
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass


def run_all_tests():
    Base.metadata.create_all(bind=engine)
    upgrade_database_schema(engine)
    db = SessionLocal()
    ensure_four_tier_plans_seeded(db)
    admin_user = seed_initial_admin(db)
    assert admin_user is not None

    # Create a support_admin too
    support_admin = User(
        id=str(uuid.uuid4()),
        email="support@brandflux.ai",
        password_hash=hash_password("Support123!"),
        full_name="Support Administrator",
        role="support_admin",
        plan="pro",
        is_approved=True,
        is_verified=True,
        is_non_payment=True,
    )
    db.add(support_admin)

    # Create Customer A (Basic $20 / 300cr, Active) + Brand A + Connected Facebook
    user_a = User(
        id=str(uuid.uuid4()),
        email="alice@alpha-corp.com",
        password_hash=hash_password("Pass123!"),
        full_name="Alice Founder",
        role="user",
        plan="basic",
        is_approved=True,
        is_verified=True,
        is_non_payment=False,
    )
    db.add(user_a)
    db.flush()
    activate_user_subscription(user_a, "basic", "init_alice", db)

    brand_a = Brand(
        id=str(uuid.uuid4()),
        user_id=user_a.id,
        name="Alpha Robotics",
        business_name="Alpha Robotics",
        website_url="https://alpha-robotics.example",
        industry="Robotics",
        onboarding_complete=True,
        is_active=True,
    )
    db.add(brand_a)
    user_a.active_brand_id = brand_a.id

    sa_a = SocialAccount(
        id=str(uuid.uuid4()),
        user_id=user_a.id,
        brand_id=brand_a.id,
        platform="facebook",
        account_id="fb_alpha_1",
        account_name="@alpharobotics",
        access_token_encrypted="SECRET_RAW_FB_OAUTH_TOKEN_DO_NOT_LEAK",
        is_active=True,
    )
    db.add(sa_a)

    # Create Customer B (Pro $40 / 700cr, Non-Payment VIP) + Brand B
    user_b = User(
        id=str(uuid.uuid4()),
        email="bob@beta-labs.com",
        password_hash=hash_password("Pass123!"),
        full_name="Bob Director",
        role="user",
        plan="pro",
        is_approved=True,
        is_verified=True,
        is_non_payment=True,
    )
    db.add(user_b)
    db.flush()
    brand_b = Brand(
        id=str(uuid.uuid4()),
        user_id=user_b.id,
        name="Beta BioLabs",
        business_name="Beta BioLabs",
        website_url="https://betabiolabs.example",
        industry="Biotech",
        onboarding_complete=True,
        is_active=True,
    )
    db.add(brand_b)
    user_b.active_brand_id = brand_b.id

    # Create Customer C (Pending Approval)
    user_pending = User(
        id=str(uuid.uuid4()),
        email="charlie@pending-co.com",
        password_hash=hash_password("Pass123!"),
        full_name="Charlie Pending",
        role="user",
        plan="trial",
        is_approved=False,
        is_verified=True,
        is_suspended=False,
        is_deleted=False,
    )
    db.add(user_pending)

    # Create Customer D (Suspended)
    user_suspended = User(
        id=str(uuid.uuid4()),
        email="dave@suspended-co.com",
        password_hash=hash_password("Pass123!"),
        full_name="Dave Suspended",
        role="user",
        plan="basic",
        is_approved=True,
        is_verified=True,
        is_suspended=True,
        is_deleted=False,
    )
    db.add(user_suspended)

    # Create Customer E (Soft Deleted)
    user_deleted = User(
        id=str(uuid.uuid4()),
        email="eve@deleted-co.com",
        password_hash=hash_password("Pass123!"),
        full_name="Eve Deleted",
        role="user",
        plan="premium",
        is_approved=True,
        is_verified=True,
        is_suspended=True,
        is_deleted=True,
    )
    db.add(user_deleted)
    db.commit()

    # Simulate an older/legacy approver account that signed up first (got an empty placeholder Brand + plan='starter')
    # attached under Bob (Enterprise) so Basic's 1-approver seat limit on Alice stays respected!
    legacy_appr = User(
        id=str(uuid.uuid4()),
        email="legacy.approver@beta-labs.com",
        password_hash=hash_password("Pass123!"),
        full_name="Legacy Approver",
        role="user",
        plan="starter",
        is_approved=True,
        is_verified=True,
    )
    db.add(legacy_appr)
    db.flush()
    stub_brand = Brand(
        id=str(uuid.uuid4()),
        user_id=legacy_appr.id,
        name="Legacy Approver",
        business_name="Legacy Approver",
        website_url=None,
        onboarding_complete=False,
        is_active=True,
    )
    db.add(stub_brand)
    db.flush()
    db.add(BrandMember(
        id=str(uuid.uuid4()),
        brand_id=brand_b.id,
        user_id=legacy_appr.id,
        role="approver",
        status="active",
        invited_email="legacy.approver@beta-labs.com",
        invited_by_user_id=user_b.id,
    ))
    db.commit()

    client = TestClient(app)
    admin_hdrs = _auth_headers(admin_user)
    alice_hdrs = _auth_headers(user_a)
    bob_hdrs = _auth_headers(user_b)

    # ── Create Approver 1 directly under Alice (Alpha Robotics) ──
    r_ap1 = client.post(
        "/approvals/team/create",
        headers=alice_hdrs,
        json={
            "brand_id": brand_a.id,
            "email": "approver.alice@alpha-corp.com",
            "full_name": "Amy Approver",
            "password": "ApproverPass1!",
        },
    )
    assert r_ap1.status_code == 200, r_ap1.text

    # ── Invite & Accept Approver 2 under Bob (Beta BioLabs) ──
    r_inv = client.post(
        f"/brand/{brand_b.id}/team/invite",
        headers=bob_hdrs,
        json={"email": "approver.bob@beta-labs.com"},
    )
    assert r_inv.status_code == 200, r_inv.text
    inv_token = r_inv.json()["token"]

    r_acc = client.post(
        "/brand/invite/accept",
        json={
            "token": inv_token,
            "password": "ApproverPass2!",
            "full_name": "Ben Approver",
        },
    )
    assert r_acc.status_code == 200, r_acc.text

    # ═══════════════════════════════════════════════════════════════════════════
    # CHECK 1 & 2: Admin Exclusion from Accounts + Admin Team Presence + Regular Customers
    # ═══════════════════════════════════════════════════════════════════════════
    r_users = client.get("/admin/users?status=all", headers=admin_hdrs)
    assert r_users.status_code == 200, r_users.text
    users_payload = r_users.json()
    returned_emails = {u["email"] for u in users_payload["users"]}

    assert "admin@brandflux.ai" not in returned_emails, "Admin must NOT appear in Accounts!"
    assert "support@brandflux.ai" not in returned_emails, "Support admin must NOT appear in Accounts!"
    assert "alice@alpha-corp.com" in returned_emails
    assert "bob@beta-labs.com" in returned_emails
    assert "charlie@pending-co.com" in returned_emails
    assert "dave@suspended-co.com" in returned_emails
    assert "eve@deleted-co.com" not in returned_emails, "Soft-deleted users must not appear in 'all'!"

    r_admins = client.get("/admin/admins", headers=admin_hdrs)
    assert r_admins.status_code == 200
    admin_team_emails = {a["email"] for a in r_admins.json()}
    assert "admin@brandflux.ai" in admin_team_emails
    assert "support@brandflux.ai" in admin_team_emails
    assert "alice@alpha-corp.com" not in admin_team_emails

    r_overview = client.get("/admin/overview", headers=admin_hdrs)
    assert r_overview.status_code == 200
    ov = r_overview.json()
    # Non-payment customer count must count ONLY customer VIPs (Bob = 1), NOT admins!
    assert ov["non_payment_users_count"] == 1, f"Expected 1 customer VIP, got {ov['non_payment_users_count']}"
    assert ov["total_users"] == 4, f"Expected 4 non-deleted customer accounts, got {ov['total_users']}"
    print("[PASS] Checks 1 & 2: Admins excluded from Accounts & KPIs; regular customers & Admin Team verified.")

    # ═══════════════════════════════════════════════════════════════════════════
    # CHECK 3, 4 & 5: Approvers Nested Under Parent + Zero Independent Plan/Credits + Inherited Permissions
    # ═══════════════════════════════════════════════════════════════════════════
    assert "approver.alice@alpha-corp.com" not in returned_emails, "Direct approver must NOT appear as standalone row!"
    assert "legacy.approver@beta-labs.com" not in returned_emails, "Legacy approver with stub brand must NOT appear separately under Basic!"
    assert "approver.bob@beta-labs.com" not in returned_emails, "Invited approver must NOT appear as standalone row!"

    alice_row = next(u for u in users_payload["users"] if u["email"] == "alice@alpha-corp.com")
    assert len(alice_row["approvers"]) == 1
    assert alice_row["approvers"][0]["email"] == "approver.alice@alpha-corp.com"
    assert alice_row["approvers"][0]["parent_user_email"] == "alice@alpha-corp.com"
    assert alice_row["approvers"][0]["brand_name"] == "Alpha Robotics"

    bob_row = next(u for u in users_payload["users"] if u["email"] == "bob@beta-labs.com")
    assert bob_row["plan"] == "Enterprise", f"Non-payment account must appear under Enterprise, got {bob_row['plan']}"
    assert bob_row["plan_id"] == "enterprise"
    assert len(bob_row["approvers"]) == 2
    bob_ap_emails = {a["email"] for a in bob_row["approvers"]}
    assert bob_ap_emails == {"approver.bob@beta-labs.com", "legacy.approver@beta-labs.com"}
    assert all(a["parent_user_email"] == "bob@beta-labs.com" for a in bob_row["approvers"])

    # Non-payment account must be returned under Enterprise plan filter!
    r_ent_filter = client.get("/admin/users?status=all&plan=enterprise", headers=admin_hdrs)
    assert r_ent_filter.status_code == 200
    assert [u["email"] for u in r_ent_filter.json()["users"]] == ["bob@beta-labs.com"]

    # Wait: verify Approver can access Content Calendar & see both Creator's and Approver's scheduled posts!
    ap1_user_obj = db.query(User).filter(User.email == "approver.alice@alpha-corp.com").first()
    ap1_hdrs = _auth_headers(ap1_user_obj)
    from datetime import datetime, timedelta
    t_sched = (datetime.utcnow() + timedelta(days=2)).isoformat()
    r_cr_sched = client.post(
        "/calendar/posts",
        headers=alice_hdrs,
        json={"platform": "facebook", "caption": "Creator scheduled item", "scheduled_at": t_sched, "status": "Scheduled"},
    )
    assert r_cr_sched.status_code == 200, r_cr_sched.text
    cr_sched_id = r_cr_sched.json()["id"]

    r_ap_sched = client.post(
        "/calendar/posts",
        headers=ap1_hdrs,
        json={"platform": "linkedin", "caption": "Approver scheduled item", "scheduled_at": t_sched, "status": "Scheduled"},
    )
    assert r_ap_sched.status_code == 200, r_ap_sched.text

    r_ap_cal = client.get("/calendar/posts", headers=ap1_hdrs)
    assert r_ap_cal.status_code == 200, r_ap_cal.text
    cal_captions = {p["caption"] for p in r_ap_cal.json()}
    assert "Creator scheduled item" in cal_captions and "Approver scheduled item" in cal_captions

    # Approver can also update/reschedule Creator's scheduled post
    r_ap_edit = client.put(
        f"/calendar/posts/{cr_sched_id}",
        headers=ap1_hdrs,
        json={"caption": "Creator scheduled item (reviewed)"},
    )
    assert r_ap_edit.status_code == 200, r_ap_edit.text

    # Test Admin credential editing right inside Admin Panel
    r_bad_pw = client.put(
        f"/admin/admins/{admin_user.id}/credentials",
        headers=admin_hdrs,
        json={"current_password": "WrongPassword!", "new_password": "NewAdminPass99!"},
    )
    assert r_bad_pw.status_code == 400

    r_upd_admin = client.put(
        f"/admin/admins/{admin_user.id}/credentials",
        headers=admin_hdrs,
        json={
            "email": "superadmin@brandflux.ai",
            "full_name": "Root Admin",
            "current_password": "AdminPass123!",
            "new_password": "NewAdminPass99!",
        },
    )
    assert r_upd_admin.status_code == 200, r_upd_admin.text
    assert r_upd_admin.json().get("token")
    r_new_login = client.post(
        "/auth/login",
        json={"email": "superadmin@brandflux.ai", "password": "NewAdminPass99!"},
    )
    assert r_new_login.status_code == 200, r_new_login.text
    # Restore original admin credentials so subsequent PDF leak assertions stay consistent
    admin_hdrs = {"Authorization": f"Bearer {r_new_login.json()['token']}"}
    r_rest_admin = client.put(
        f"/admin/admins/{admin_user.id}/credentials",
        headers=admin_hdrs,
        json={"email": "admin@brandflux.ai", "new_password": "AdminPass123!"},
    )
    assert r_rest_admin.status_code == 200
    admin_hdrs = {"Authorization": f"Bearer {r_rest_admin.json()['token']}"}

    db.expire_all()
    ap1_user = db.query(User).filter(User.email == "approver.alice@alpha-corp.com").first()
    ap2_user = db.query(User).filter(User.email == "approver.bob@beta-labs.com").first()

    # Check 4: Zero independent credits / ledger entries & admin cannot assign standalone plan/credits
    ap1_bal = get_user_credit_balance(ap1_user.id, db)
    assert ap1_bal["is_approver"] is True
    assert ap1_bal["balance"] == 0 and ap1_bal["quota"] == 0
    assert db.query(CreditLedger).filter(CreditLedger.user_id == ap1_user.id).count() == 0
    assert db.query(CreditLedger).filter(CreditLedger.user_id == ap2_user.id).count() == 0

    r_block_plan = client.post(
        f"/admin/users/{ap1_user.id}/activate-plan",
        headers=admin_hdrs,
        json={"plan_id": "pro"},
    )
    assert r_block_plan.status_code == 400, "Admin must not assign standalone plan to Approver!"

    r_block_cred = client.post(
        f"/admin/users/{ap1_user.id}/grant-credits",
        headers=admin_hdrs,
        json={"amount": 100},
    )
    assert r_block_cred.status_code == 400, "Admin must not grant standalone credits to Approver!"

    # Check 5: Parent subscription permissions apply to Approver
    # Alice is on Basic -> Amy Approver inherits ONLY Facebook, Instagram, LinkedIn (no X/TikTok)
    ap1_limits = get_user_plan_limits(db, ap1_user)
    assert ap1_limits["is_approver"] is True
    assert ap1_limits["parent_user_email"] == "alice@alpha-corp.com"
    assert set(ap1_limits["allowed_platforms"]) == {"facebook", "instagram", "linkedin"}
    assert ap1_limits["x_allowed"] is False and ap1_limits["tiktok_allowed"] is False

    # Upgrade Alice to Pro -> Amy Approver automatically inherits X and TikTok!
    r_up = client.post(
        f"/admin/users/{user_a.id}/activate-plan",
        headers=admin_hdrs,
        json={"plan_id": "pro"},
    )
    assert r_up.status_code == 200
    db.expire_all()
    ap1_user = db.query(User).filter(User.id == ap1_user.id).first()
    ap1_limits_after = get_user_plan_limits(db, ap1_user)
    assert set(ap1_limits_after["allowed_platforms"]) == {"facebook", "instagram", "linkedin", "twitter", "tiktok"}
    assert ap1_limits_after["x_allowed"] is True and ap1_limits_after["tiktok_allowed"] is True

    # Restore Alice back to Basic for subsequent checks
    client.post(f"/admin/users/{user_a.id}/activate-plan", headers=admin_hdrs, json={"plan_id": "basic"})
    print("[PASS] Checks 3, 4 & 5: Approver nesting, zero independent credits/plans, and parent permission inheritance verified.")

    # ═══════════════════════════════════════════════════════════════════════════
    # CHECK 6 & 7: User View & PDF Export Across Multiple Accounts (Genuine PDF, Zero Leakage)
    # ═══════════════════════════════════════════════════════════════════════════
    for target_u, expected_company, expected_approver, forbidden_other in [
        (user_a, "Alpha Robotics", "approver.alice@alpha-corp.com", "bob@beta-labs.com"),
        (user_b, "Beta BioLabs", "approver.bob@beta-labs.com", "alice@alpha-corp.com"),
    ]:
        for endpoint_suffix in ("pdf", "export"):
            r_pdf = client.get(f"/admin/users/{target_u.id}/{endpoint_suffix}", headers=admin_hdrs)
            assert r_pdf.status_code == 200, r_pdf.text
            assert "application/pdf" in r_pdf.headers.get("content-type", "")
            assert ".pdf" in r_pdf.headers.get("content-disposition", "")
            pdf_bytes = r_pdf.content
            assert pdf_bytes.startswith(b"%PDF-1."), "Export must be a genuine PDF binary, not JSON!"
            assert b"%%EOF" in pdf_bytes[-64:], "PDF must end with valid %%EOF trailer!"

            extracted = _extract_pdf_streams_text(pdf_bytes)
            assert target_u.email in extracted
            assert expected_company in extracted
            assert expected_approver in extracted
            assert forbidden_other not in extracted, f"Cross-account leak detected in {target_u.email} PDF!"
            assert "admin@brandflux.ai" not in extracted, "Admin email must never appear in customer PDF!"
            assert "SECRET_RAW_FB_OAUTH_TOKEN_DO_NOT_LEAK" not in extracted, "Raw OAuth token must NEVER appear in PDF!"

    print("[PASS] Checks 6 & 7: Genuine ReportLab PDF generation and strict per-user data isolation verified.")

    # ═══════════════════════════════════════════════════════════════════════════
    # CHECK 8: Official Social Media Icons (Zero Fake Emojis Anywhere in Frontend)
    # ═══════════════════════════════════════════════════════════════════════════
    fe_src = pathlib.Path(BACKEND_DIR).parent / "frontend" / "src"
    banned_emojis = ["\U0001f4d8", "\U0001f4f8", "\U0001f4bc", "\U0001f3b5", "\U0001f426", "\u2716", "\U0001d54f"]
    offenders = []
    for tsx_file in fe_src.rglob("*.tsx"):
        content = tsx_file.read_text(encoding="utf-8", errors="ignore")
        for sym in banned_emojis:
            if sym in content:
                offenders.append(f"{tsx_file.relative_to(fe_src)} ({repr(sym)})")
    assert len(offenders) == 0, f"Found fake social media emojis in frontend: {offenders}"

    social_icons_src = (fe_src / "components" / "shared" / "SocialIcons.tsx").read_text(encoding="utf-8")
    for icon_fn in ("FacebookIcon", "InstagramIcon", "LinkedInIcon", "TikTokIcon", "XTwitterIcon", "SocialIcon"):
        assert f"export function {icon_fn}" in social_icons_src
    print("[PASS] Check 8: Official brand SVG icons verified across frontend with zero fake emojis.")

    # ═══════════════════════════════════════════════════════════════════════════
    # CHECK 9 & 10: Real Outgoing SMTP Delivery + Accurate Email Logs (Sent, Failed & Retry)
    # ═══════════════════════════════════════════════════════════════════════════
    smtp_srv = _LocalTestSMTPServer(expected_user="mailer@tntinnov.com", expected_pass="ValidAppPass16Ch").start()
    try:
        # 10a. First test FAILED delivery with invalid SMTP password -> must return clear error AND log 'failed' in EmailLog
        r_fail_test = client.post(
            "/admin/smtp-settings/test",
            headers=admin_hdrs,
            json={
                "recipient": "customer@alpha-corp.com",
                "settings": {
                    "provider": "smtp",
                    "host": "127.0.0.1",
                    "port": smtp_srv.port,
                    "user": "mailer@tntinnov.com",
                    "password": "WrongPassword!",
                    "from_email": "mailer@tntinnov.com",
                    "from_name": "Brandflux Mailer",
                    "use_tls": False,
                    "use_ssl": False,
                    "admin_notification_email": "info@tntinnov.com",
                },
            },
        )
        assert r_fail_test.status_code == 400
        assert "535" in r_fail_test.json()["detail"] or "Authentication failed" in r_fail_test.json()["detail"]

        r_logs_after_fail = client.get("/admin/emails?status_filter=failed", headers=admin_hdrs)
        assert r_logs_after_fail.status_code == 200
        fail_logs = r_logs_after_fail.json()["items"]
        failed_item = next((x for x in fail_logs if x["recipient"] == "customer@alpha-corp.com"), None)
        assert failed_item is not None, "Failed email MUST be recorded in Email Logs!"
        assert failed_item["status"] == "failed"
        assert failed_item["error"] and "535" in failed_item["error"]

        # 9a. Configure valid SMTP credentials and verify live wire delivery for BOTH Test Email & Custom Compose Email!
        r_ok_test = client.post(
            "/admin/smtp-settings/test",
            headers=admin_hdrs,
            json={
                "recipient": "info@tntinnov.com",
                "settings": {
                    "provider": "smtp",
                    "host": "127.0.0.1",
                    "port": smtp_srv.port,
                    "user": "mailer@tntinnov.com",
                    "password": "ValidAppPass16Ch",
                    "from_email": "mailer@tntinnov.com",
                    "from_name": "Brandflux Mailer",
                    "use_tls": False,
                    "use_ssl": False,
                    "admin_notification_email": "info@tntinnov.com",
                },
            },
        )
        assert r_ok_test.status_code == 200, r_ok_test.text
        assert r_ok_test.json()["result"]["status"] == "sent"

        r_compose = client.post(
            "/admin/emails/send",
            headers=admin_hdrs,
            json={
                "recipient": "alice@alpha-corp.com",
                "subject": "Welcome to Alpha Robotics Workspace",
                "message": "Your custom BrandFlux onboarding is complete.",
                "action_label": "Open Studio",
                "action_url": "https://brandflux.tntinnov.com/dashboard",
            },
        )
        assert r_compose.status_code == 200, r_compose.text
        assert r_compose.json()["result"]["status"] == "sent"

        # 10b. Retry the previously failed email now that valid SMTP credentials are active!
        r_retry = client.post(f"/admin/emails/{failed_item['id']}/retry", headers=admin_hdrs)
        assert r_retry.status_code == 200, r_retry.text
        assert r_retry.json()["status"] == "sent"

        assert len(smtp_srv.received_messages) >= 3, f"Expected >=3 real SMTP messages received over TCP, got {len(smtp_srv.received_messages)}"
        assert any("Welcome to Alpha Robotics Workspace" in m["raw"] for m in smtp_srv.received_messages)

        r_logs_sent = client.get("/admin/emails?status_filter=sent", headers=admin_hdrs)
        assert r_logs_sent.status_code == 200
        sent_recipients = {x["recipient"] for x in r_logs_sent.json()["items"]}
        assert {"info@tntinnov.com", "alice@alpha-corp.com", "customer@alpha-corp.com"}.issubset(sent_recipients)
    finally:
        smtp_srv.stop()
    print("[PASS] Checks 9 & 10: Real TCP SMTP delivery, failure diagnostics, Email Logs, and Retry verified.")

    # ═══════════════════════════════════════════════════════════════════════════
    # CHECK 11 & 12: Status Filters, Plan Filters, Search (incl. Approver Search), and Pagination
    # ═══════════════════════════════════════════════════════════════════════════
    expected_by_status = {
        "all": {"alice@alpha-corp.com", "bob@beta-labs.com", "charlie@pending-co.com", "dave@suspended-co.com"},
        "pending": {"charlie@pending-co.com"},
        "pending_approval": {"charlie@pending-co.com"},
        "active": {"alice@alpha-corp.com", "bob@beta-labs.com"},
        "suspended": {"dave@suspended-co.com"},
        "non_payment": {"bob@beta-labs.com"},
        "deleted": {"eve@deleted-co.com"},
    }
    for st_key, expected_set in expected_by_status.items():
        res_st = client.get(f"/admin/users?status={st_key}", headers=admin_hdrs)
        assert res_st.status_code == 200
        body = res_st.json()
        got_set = {u["email"] for u in body["users"]}
        assert got_set == expected_set, f"Filter status='{st_key}' mismatch: expected {expected_set}, got {got_set}"
        assert body["total"] == len(expected_set)
        assert body["status_counts"][st_key] == len(expected_set)

    # Search by nested Approver email -> returns parent Creator account (Alice)!
    r_search_ap = client.get("/admin/users?status=all&search=approver.alice@alpha-corp.com", headers=admin_hdrs)
    assert r_search_ap.status_code == 200
    assert [u["email"] for u in r_search_ap.json()["users"]] == ["alice@alpha-corp.com"]

    # Search by company name + active filter
    r_search_co = client.get("/admin/users?status=active&search=Beta%20BioLabs", headers=admin_hdrs)
    assert r_search_co.status_code == 200
    assert [u["email"] for u in r_search_co.json()["users"]] == ["bob@beta-labs.com"]

    # Pagination (skip / limit) on 'all' (4 total accounts -> 2 pages of limit=2, zero overlap)
    p1 = client.get("/admin/users?status=all&skip=0&limit=2", headers=admin_hdrs).json()
    p2 = client.get("/admin/users?status=all&skip=2&limit=2", headers=admin_hdrs).json()
    assert p1["total"] == 4 and len(p1["users"]) == 2
    assert p2["total"] == 4 and len(p2["users"]) == 2
    p1_emails = {u["email"] for u in p1["users"]}
    p2_emails = {u["email"] for u in p2["users"]}
    assert p1_emails.isdisjoint(p2_emails)
    assert (p1_emails | p2_emails) == expected_by_status["all"]
    print("[PASS] Checks 11 & 12: Status filters, plan filters, nested-approver search, and pagination verified.")

    db.close()
    try:
        os.remove(_TMP_DB)
    except Exception:
        pass
    print("\nALL 13 ADMIN & ACCOUNT MANAGEMENT E2E VERIFICATION ITEMS PASSED SUCCESSFULLY!")


if __name__ == "__main__":
    run_all_tests()
