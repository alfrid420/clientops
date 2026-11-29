"""KB search tests + handover/health tests + comms log tests."""
from datetime import date, timedelta

from conftest import make_incident, make_milestone

from app.logic import build_handover, health_score


# --- KB ----------------------------------------------------------------------

def _seed_kb(session):
    from app.models import KBArticle
    rows = [
        KBArticle(title="Invoice sync failure — runbook", body="Invoices do not sync. Check the delivery log.",
                  category="Runbooks", tags="invoice, sync", is_runbook=True),
        KBArticle(title="Setting up SSO (SAML)", body="Send your IdP metadata URL to your implementer.",
                  category="Configuration", tags="sso, saml"),
        KBArticle(title="Webhook retries", body="Retries mean the destination is slow.",
                  category="Troubleshooting", tags="webhook, retry"),
    ]
    session.add_all(rows)
    session.commit()
    return rows


def test_kb_search_title_match_first(client, session, users, admin_headers):
    _seed_kb(session)
    resp = client.get("/api/kb/search", params={"q": "invoice"}, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()[0]["title"].startswith("Invoice sync")


def test_kb_search_tag_match(client, session, users, admin_headers):
    _seed_kb(session)
    resp = client.get("/api/kb/search", params={"q": "saml"}, headers=admin_headers)
    assert resp.status_code == 200
    assert any("SSO" in a["title"] for a in resp.json())


def test_kb_search_no_match_empty(client, session, users, admin_headers):
    _seed_kb(session)
    resp = client.get("/api/kb/search", params={"q": "zebra"}, headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json() == []


def test_kb_search_too_short_rejected(client, users, admin_headers):
    assert client.get("/api/kb/search", params={"q": "x"}, headers=admin_headers).status_code == 422


def test_kb_runbooks_filter(client, session, users, admin_headers):
    _seed_kb(session)
    resp = client.get("/api/kb", params={"runbooks_only": True}, headers=admin_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["is_runbook"] is True


def test_kb_create_staff_only(client, users, cust_headers, admin_headers):
    assert client.post("/api/kb", headers=cust_headers,
                       json={"title": "Sneaky", "body": "x" * 20}).status_code == 403
    resp = client.post("/api/kb", headers=admin_headers,
                       json={"title": "New article", "body": "Useful content here." * 2,
                             "category": "How-to", "is_runbook": False})
    assert resp.status_code == 201


def test_kb_helpful_counter(client, session, users, cust_headers):
    rows = _seed_kb(session)
    resp = client.post(f"/api/kb/{rows[0].id}/helpful", headers=cust_headers)
    assert resp.status_code == 200
    assert resp.json()["helpful_count"] == 1


def test_kb_customer_can_read(client, session, users, cust_headers):
    _seed_kb(session)
    assert client.get("/api/kb", headers=cust_headers).status_code == 200


# --- handover (pure logic + API) ----------------------------------------------

def test_build_handover_markdown_contains_key_sections():
    ws = {"id": 1, "company": "Northwind Traders", "plan": "Professional",
          "status": "configuring", "target_go_live": "2026-12-20",
          "owner": "Iris", "contact_name": "Nina", "contact_email": "nina@example.com"}
    ms = [{"title": "Kickoff", "status": "completed", "due_date": "2026-11-01",
           "evidence": "Signed off", "overdue": False},
          {"title": "Config", "status": "in_progress", "due_date": "2026-12-01",
           "evidence": None, "overdue": False}]
    incs = [{"title": "Sync stopped", "severity": "P1", "status": "resolved",
             "resolution": "Key rotated"}]
    h = build_handover(ws, ms, incs, config_count=6, comms_count=5)
    assert h["progress"]["percent"] == 50
    assert h["incidents_resolved"] == 1
    assert h["incidents_open"] == 0
    assert "Northwind Traders" in h["markdown"]
    assert "Key rotated" in h["markdown"]
    assert "6 configuration entries" in h["markdown"]
    assert "secrets masked" in h["markdown"]


def test_handover_api_generates_and_measures(client, session, users, admin_headers):
    make_milestone(session, users["ws1"], title="Kickoff", status="completed",
                   evidence="Done", order=1)
    make_milestone(session, users["ws1"], title="Config", status="in_progress", order=2)
    make_incident(session, users["ws1"], severity="P1", status="resolved")
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/handover", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["company"] == "Northwind Traders"
    assert body["progress"]["percent"] == 50
    assert body["incidents_resolved"] == 1
    assert "generation_ms" in body
    assert body["generation_ms"] >= 0
    assert "Go-live & support handover" in body["markdown"]


def test_handover_missing_workspace_404(client, admin_headers):
    assert client.get("/api/workspaces/9999/handover", headers=admin_headers).status_code == 404


# --- health -------------------------------------------------------------------

def test_health_score_red_on_open_critical():
    assert health_score(80, open_critical=1, overdue=0)[0] == "Red"


def test_health_score_red_on_many_overdue():
    assert health_score(80, open_critical=0, overdue=3)[0] == "Red"


def test_health_score_amber_on_overdue():
    assert health_score(80, open_critical=0, overdue=1)[0] == "Amber"


def test_health_score_green_when_clean():
    assert health_score(90, open_critical=0, overdue=0) == ("Green", 90)


def test_health_api(client, session, users, admin_headers):
    make_milestone(session, users["ws1"], title="Kickoff", status="completed",
                   evidence="x", order=1)
    make_milestone(session, users["ws1"], title="Late", status="in_progress",
                   due=date.today() - timedelta(days=2), order=2)
    make_incident(session, users["ws1"], severity="P1", status="open")
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/health", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["health"] == "Red"
    assert body["progress"]["percent"] == 50
    assert body["open_critical_incidents"] == 1
    assert len(body["overdue_milestones"]) == 1
    assert body["overdue_milestones"][0]["title"] == "Late"


def test_health_api_customer_own_workspace(client, session, users, cust_headers):
    make_milestone(session, users["ws1"], title="Kickoff", status="completed",
                   evidence="x", order=1)
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/health", headers=cust_headers)
    assert resp.status_code == 200
    assert resp.json()["health"] == "Green"


# --- comms ---------------------------------------------------------------------

def test_comms_create_and_list(client, users, admin_headers, cust_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/comms", headers=admin_headers,
                       json={"kind": "decision", "title": "SSO via SAML",
                             "body": "Customer IdP supports SAML only."})
    assert resp.status_code == 201
    resp2 = client.get(f"/api/workspaces/{users['ws1'].id}/comms", headers=cust_headers)
    assert resp2.status_code == 200
    assert resp2.json()[0]["kind"] == "decision"


def test_comms_internal_only_hidden_from_customer(client, users, admin_headers, cust_headers):
    client.post(f"/api/workspaces/{users['ws1'].id}/comms", headers=admin_headers,
                json={"kind": "assumption", "title": "Volume assumption",
                      "body": "Assuming 400 invoices/day.", "visible_to_customer": False})
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/comms", headers=cust_headers)
    assert resp.json() == []
    resp2 = client.get(f"/api/workspaces/{users['ws1'].id}/comms", headers=admin_headers)
    assert len(resp2.json()) == 1


def test_comms_invalid_kind_rejected(client, users, admin_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/comms", headers=admin_headers,
                       json={"kind": "gossip", "title": "X", "body": "Y"})
    assert resp.status_code == 422


def test_comms_customer_cannot_create(client, users, cust_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/comms", headers=cust_headers,
                       json={"kind": "status_update", "title": "Hi", "body": "Hello"})
    assert resp.status_code == 403


# --- audit + workspace CRUD ------------------------------------------------------

def test_audit_log_records_milestone_create(client, session, users, admin_headers):
    client.post(f"/api/workspaces/{users['ws1'].id}/milestones", headers=admin_headers,
                json={"title": "Training"})
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/audit", headers=admin_headers)
    assert resp.status_code == 200
    assert any(a["entity"] == "milestone" and a["action"] == "create"
               for a in resp.json())


def test_workspace_create_and_patch(client, admin_headers):
    r = client.post("/api/workspaces", headers=admin_headers, json={
        "company": "New Customer", "contact_name": "Nina", "contact_email": "n@example.com",
        "target_go_live": str(date.today() + timedelta(days=30))})
    assert r.status_code == 201
    wid = r.json()["id"]
    r2 = client.patch(f"/api/workspaces/{wid}", headers=admin_headers,
                      json={"status": "configuring"})
    assert r2.status_code == 200
    assert r2.json()["status"] == "configuring"


def test_workspace_invalid_status_rejected(client, admin_headers):
    r = client.post("/api/workspaces", headers=admin_headers, json={
        "company": "Xx", "contact_name": "Nina", "contact_email": "n@example.com"})
    wid = r.json()["id"]
    assert client.patch(f"/api/workspaces/{wid}", headers=admin_headers,
                        json={"status": "flying"}).status_code == 422


def test_ecosystem_status_shape(client, admin_headers):
    # Hits the live internet; only assert the honest shape, not health.
    resp = client.get("/api/ecosystem/status", headers=admin_headers)
    assert resp.status_code == 200
    body = resp.json()
    assert body["mode"] == "live-check"
    assert body["total"] == 6
    assert len(body["services"]) == 6
    for s in body["services"]:
        assert "ok" in s and "latency_ms" in s and "url" in s
