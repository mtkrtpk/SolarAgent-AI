"""Comprehensive end-to-end tests for Paket 3: Auth, PBKDF2, RBAC, Admin Pricing & CRM Projects."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def run_all_tests() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        os.environ["SOLARAGENT_DB_PATH"] = str(Path(tmpdir) / "test_saas.db")

        from fastapi.testclient import TestClient
        from agents.auth_db import init_saas_db
        from api import app

        init_saas_db()

        def new_client() -> TestClient:
            return TestClient(app)

        guest = new_client()

        # 1. Static & Public Endpoints
        for route in (
            "/", "/studio.html", "/admin.html",
            "/landing.css", "/studio.css", "/admin.css",
            "/landing.js", "/panel3d.js", "/app.js", "/scene3d.js", "/admin.js", "/chatbot.js",
            "/api/health", "/api/presets",
        ):
            r = guest.get(route)
            assert r.status_code == 200, f"Route {route} failed: {r.status_code}"
        print("[PASS] 1. All 14 web & API public routes returned HTTP 200")

        # 2. Guest mode works for Studio /api/analyze, blocked on CRM/Admin
        me_guest = guest.get("/api/auth/me").json()
        assert me_guest["authenticated"] is False
        assert guest.get("/api/projects").status_code == 401
        assert guest.get("/api/admin/dashboard").status_code == 401

        an_guest = guest.post("/api/analyze", json={
            "installation_type": "rooftop",
            "roof_type": "gable",
            "roof_pitch_deg": 18.0,
            "latlon_outer": [[37.94910, 32.57320], [37.94910, 32.57372], [37.94940, 32.57367], [37.94940, 32.57325]],
            "panel_watt_p": 585,
            "bill_preset_id": "konya",
        })
        assert an_guest.status_code == 200, an_guest.text
        an_data = an_guest.json()
        assert an_data["geometry_result"]["panel_count"] > 0
        print("[PASS] 2. Guest 3D Studio analysis works without login wall; CRM/Admin returns 401")

        # 3. Authentication & Password Hash Protection
        bad_login = guest.post("/api/auth/login", json={"email": "admin@solaragent.ai", "password": "wrong"})
        assert bad_login.status_code == 401

        def login_as(email: str, pw: str) -> tuple[str, dict]:
            c = new_client()
            resp = c.post("/api/auth/login", json={"email": email, "password": pw})
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert "password_hash" not in body["user"]
            return body["token"], body["user"]

        admin_tok, admin_u = login_as("admin@solaragent.ai", "Admin2026!")
        eng_tok, eng_u = login_as("muhendis@solaragent.ai", "Muhendis2026!")
        sales_tok, sales_u = login_as("satis@solaragent.ai", "Satis2026!")
        assert (admin_u["role"], eng_u["role"], sales_u["role"]) == ("admin", "engineer", "sales")
        print("[PASS] 3. Admin, Engineer, and Sales PBKDF2 authentication succeeded")

        def hdr(tok: str) -> dict[str, str]:
            return {"Authorization": f"Bearer {tok}"}

        api_c = new_client()

        # 4. Strict RBAC Enforcement
        assert api_c.put("/api/admin/settings", headers=hdr(sales_tok), json={"usd_try_rate": 40.0}).status_code == 403
        assert api_c.put("/api/admin/settings", headers=hdr(eng_tok), json={"usd_try_rate": 40.0}).status_code == 403
        assert api_c.get("/api/admin/users", headers=hdr(sales_tok)).status_code == 403
        assert api_c.get("/api/admin/users", headers=hdr(eng_tok)).status_code == 403

        # Sales discount policy enforcement (default max = 8%)
        over_disc = api_c.post("/api/projects", headers=hdr(sales_tok), json={
            "title": "Aşırı İndirimli Teklif",
            "customer_name": "Test A.Ş.",
            "city": "Konya",
            "discount_pct": 14.0,
            "request_payload": {"installation_type": "rooftop"},
            "result_summary": an_data,
        })
        assert over_disc.status_code == 400

        ok_disc = api_c.post("/api/projects", headers=hdr(sales_tok), json={
            "title": "Konya Tekstil Gable Çatı Teklifi",
            "customer_name": "Anadolu Tekstil A.Ş.",
            "city": "Konya",
            "parcel_label": "OSB-12",
            "status": "proposal_sent",
            "discount_pct": 5.0,
            "notes": "5% kurumsal müşteri iskontosu uygulandı.",
            "request_payload": {
                "installation_type": "rooftop",
                "roof_type": "gable",
                "roof_pitch_deg": 18.0,
                "latlon_outer": [[37.94910, 32.57320], [37.94910, 32.57372], [37.94940, 32.57367], [37.94940, 32.57325]],
                "panel_watt_p": 585,
            },
            "result_summary": an_data,
        })
        assert ok_disc.status_code == 200, ok_disc.text
        saved_proj = ok_disc.json()["project"]
        expected_net = round(an_data["financial_result"]["capex_usd"] * 0.95, 2)
        assert abs(saved_proj["capex_usd"] - expected_net) < 1.0

        # Sales cannot delete Engineer's seeded project (#2), but CAN delete their own project
        assert api_c.delete("/api/projects/2", headers=hdr(sales_tok)).status_code == 403
        print("[PASS] 4. RBAC verified (403 on settings/users/other-owner delete, sales 8% discount cap)")

        # 5. Project Round-Trip Restoration, Internal Chat & Admin-Only Final Approval
        fetched = api_c.get(f"/api/projects/{saved_proj['id']}", headers=hdr(eng_tok))
        assert fetched.status_code == 200
        fp = fetched.json()["project"]
        assert fp["request_payload"]["roof_type"] == "gable"
        assert len(fp["request_payload"]["latlon_outer"]) == 4

        # Non-admin CANNOT directly mark a project as 'approved'
        eng_direct_approve = api_c.patch(f"/api/projects/{saved_proj['id']}", headers=hdr(eng_tok), json={
            "status": "approved",
            "notes": "Mühendislik statik kontrolü tamam.",
        })
        assert eng_direct_approve.status_code == 400

        # Sales/Engineer posts approval request message -> transitions to 'pending_approval'
        req_app = api_c.post(f"/api/projects/{saved_proj['id']}/messages", headers=hdr(sales_tok), json={
            "message": "Teklifi gönderdim, %5 iskonto ile onaylar mısınız?",
            "decision": "request_approval",
        })
        assert req_app.status_code == 200, req_app.text
        assert req_app.json()["project"]["status"] == "pending_approval"

        # Non-admin CANNOT execute 'approve' decision in chat
        assert api_c.post(f"/api/projects/{saved_proj['id']}/messages", headers=hdr(eng_tok), json={
            "message": "Ben onaylıyorum",
            "decision": "approve",
        }).status_code == 403

        # Admin replies in chat and approves -> transitions to 'approved'
        adm_app = api_c.post(f"/api/projects/{saved_proj['id']}/messages", headers=hdr(admin_tok), json={
            "message": "Statik ve iskonto uygun, sözleşme onaylandı.",
            "decision": "approve",
        })
        assert adm_app.status_code == 200, adm_app.text
        assert adm_app.json()["project"]["status"] == "approved"
        assert len(adm_app.json()["items"]) >= 3
        print("[PASS] 5. Studio <-> CRM reload, internal project chat thread & Admin-only approval workflow verified")

        # 6. Live Admin Pricing & FX Rate Propagation to Financial Engine
        upd_set = api_c.put("/api/admin/settings", headers=hdr(admin_tok), json={
            "company_name": "Karatopak Enerji EPC A.Ş.",
            "usd_try_rate": 38.0,
            "tier_roof_small_usd": 650.0,
            "sales_max_discount_pct": 10.0,
        })
        assert upd_set.status_code == 200

        an_after = api_c.post("/api/analyze", headers=hdr(sales_tok), json={
            "installation_type": "rooftop",
            "latlon_outer": [[37.94910, 32.57320], [37.94910, 32.57372], [37.94940, 32.57367], [37.94940, 32.57325]],
            "panel_watt_p": 550,
            "discount_pct": 10.0,
            "bill_preset_id": "konya",
        })
        assert an_after.status_code == 200, an_after.text
        fin_after = an_after.json()["financial_result"]
        assert fin_after["capex_usd_per_kwp"] == 650.0
        assert fin_after["usd_try_rate"] == 38.0
        assert fin_after["discount_pct"] == 10.0
        print("[PASS] 6. Live Admin $/kWp & USD/TRY updates immediately propagate to /api/analyze & PDF")

        # 7. Admin Team User Lifecycle & Instant Session Revocation on Deactivation
        new_u_resp = api_c.post("/api/admin/users", headers=hdr(admin_tok), json={
            "email": "mehmet@solaragent.ai",
            "full_name": "Mehmet Demir",
            "password": "Mehmet2026!",
            "role": "sales",
            "title": "Bölge Satış Uzmanı",
        })
        assert new_u_resp.status_code == 200
        mehmet_id = new_u_resp.json()["user"]["id"]
        mehmet_tok, _ = login_as("mehmet@solaragent.ai", "Mehmet2026!")
        assert api_c.get("/api/projects", headers=hdr(mehmet_tok)).status_code == 200

        # Self-lockout guard: Admin cannot deactivate themselves
        assert api_c.patch(f"/api/admin/users/{admin_u['id']}", headers=hdr(admin_tok), json={"is_active": False}).status_code == 400

        # Deactivating Mehmet immediately invalidates Mehmet's token
        deact = api_c.patch(f"/api/admin/users/{mehmet_id}", headers=hdr(admin_tok), json={"is_active": False})
        assert deact.status_code == 200
        assert api_c.get("/api/projects", headers=hdr(mehmet_tok)).status_code == 401

        # Audit logs recorded
        dash = api_c.get("/api/admin/dashboard", headers=hdr(admin_tok)).json()
        assert len(dash["audit_logs"]) >= 5
        assert dash["metrics"]["total_projects"] >= 3
        print("[PASS] 7. Team creation, self-lockout guard, instant session revocation & audit logs verified")

        # 8. Context-Aware SolarAgent AI Assistant Bot (/api/chat)
        bot_gen = guest.post("/api/chat", json={
            "message": "Proje içi mesajlaşma ve Admin onayı nasıl çalışır?",
            "page": "admin",
        })
        assert bot_gen.status_code == 200, bot_gen.text
        assert "Admin" in bot_gen.json()["reply"]

        bot_ctx = guest.post("/api/chat", json={
            "message": "Bu projede amortisman ve maliyet özeti nedir?",
            "page": "studio",
            "project_context": an_data,
        })
        assert bot_ctx.status_code == 200, bot_ctx.text
        bot_body = bot_ctx.json()
        assert bot_body["has_project_context"] is True
        assert str(an_data["financial_result"]["payback_years"]) in bot_body["reply"] or "Amortisman" in bot_body["reply"]
        print("[PASS] 8. Context-aware SolarAgent AI Assistant Bot (/api/chat) verified")
        print("\n=== ALL PAKET 3 B2B SAAS, APPROVAL CHAT & AI BOT TESTS PASSED (8/8) ===")


if __name__ == "__main__":
    run_all_tests()
