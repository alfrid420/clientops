"""RBAC + tenant isolation: the security core of ClientOps.

A customer must never see another tenant's workspace, milestones, config,
incidents, comms or internal notes — and must never be able to change
staff-only data. Every check here runs against the real API.
"""
from datetime import date, timedelta

from conftest import make_incident, make_milestone, make_workspace


def test_customer_lists_only_own_workspace(client, users, cust_headers):
    resp = client.get("/api/workspaces", headers=cust_headers)
    assert resp.status_code == 200
    companies = [w["company"] for w in resp.json()]
    assert companies == ["Northwind Traders"]


def test_customer_cannot_get_other_workspace(client, users, cust_headers):
    resp = client.get(f"/api/workspaces/{users['ws2'].id}", headers=cust_headers)
    assert resp.status_code == 404  # 404, not 403 — existence must not leak


def test_customer_cannot_list_other_workspace_milestones(client, users, cust_headers):
    resp = client.get(f"/api/workspaces/{users['ws2'].id}/milestones", headers=cust_headers)
    assert resp.status_code == 404


def test_customer_cannot_create_workspace(client, users, cust_headers):
    resp = client.post("/api/workspaces", headers=cust_headers, json={
        "company": "Sneaky Co", "contact_name": "Sneaky", "contact_email": "s@example.com"})
    assert resp.status_code == 403


def test_customer_cannot_change_workspace_status(client, users, cust_headers):
    resp = client.patch(f"/api/workspaces/{users['ws1'].id}", headers=cust_headers,
                        json={"status": "live"})
    assert resp.status_code == 403


def test_customer_cannot_create_milestone(client, users, cust_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/milestones", headers=cust_headers,
                       json={"title": "Sneaky milestone"})
    assert resp.status_code == 403


def test_customer_cannot_create_config(client, users, cust_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/config", headers=cust_headers,
                       json={"key": "x", "value": "y"})
    assert resp.status_code == 403


def test_customer_cannot_update_incident(client, session, users, cust_headers):
    inc = make_incident(session, users["ws1"])
    resp = client.patch(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}",
                        headers=cust_headers, json={"status": "resolved",
                                                    "resolution": "done"})
    assert resp.status_code == 403


def test_customer_cannot_escalate(client, session, users, cust_headers):
    inc = make_incident(session, users["ws1"])
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}/escalate",
                       headers=cust_headers, json={})
    assert resp.status_code == 403


def test_customer_cannot_get_handover(client, users, cust_headers):
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/handover", headers=cust_headers)
    assert resp.status_code == 403


def test_customer_cannot_read_audit_log(client, users, cust_headers):
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/audit", headers=cust_headers)
    assert resp.status_code == 403


def test_customer_sees_no_internal_notes_on_incident(client, session, users, cust_headers):
    inc = make_incident(session, users["ws1"])
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}",
                      headers=cust_headers)
    assert resp.status_code == 200
    assert "internal_notes" not in resp.json()
    assert resp.json()["customer_message"] == "Something is wrong."


def test_customer_sees_no_internal_workspace_notes(client, session, users, cust_headers):
    ws = users["ws1"]
    ws.notes = "Internal: CFO is difficult, escalate carefully."
    session.commit()
    resp = client.get(f"/api/workspaces/{ws.id}", headers=cust_headers)
    assert resp.status_code == 200
    assert "notes" not in resp.json()


def test_staff_sees_internal_notes(client, session, users, admin_headers):
    ws = users["ws1"]
    ws.notes = "Internal: CFO is difficult."
    session.commit()
    resp = client.get(f"/api/workspaces/{ws.id}", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()["notes"] == "Internal: CFO is difficult."


def test_implementer_can_do_staff_work(client, users, impl_headers):
    resp = client.post("/api/workspaces", headers=impl_headers, json={
        "company": "New Co", "contact_name": "Nina", "contact_email": "n@example.com"})
    assert resp.status_code == 201


def test_unauthenticated_cannot_list_workspaces(client):
    assert client.get("/api/workspaces").status_code == 401


def test_customer_cannot_see_other_tenant_incident(client, session, users, cust_headers):
    inc = make_incident(session, users["ws2"], title="Acme secret incident")
    resp = client.get(f"/api/workspaces/{users['ws2'].id}/incidents/{inc.id}",
                      headers=cust_headers)
    assert resp.status_code == 404


def test_customer_cannot_see_other_tenant_config(client, session, users, cust_headers):
    from app.models import ConfigEntry
    from app.security import encrypt_value
    session.add(ConfigEntry(workspace_id=users["ws2"].id, key="api_key",
                            value_enc=encrypt_value("sk-acme-secret"), is_secret=True))
    session.commit()
    resp = client.get(f"/api/workspaces/{users['ws2'].id}/config", headers=cust_headers)
    assert resp.status_code == 404


def test_customer_can_log_incident_in_own_workspace(client, users, cust_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/incidents", headers=cust_headers,
                       json={"title": "Portal is slow", "severity": "P3"})
    assert resp.status_code == 201
    assert resp.json()["title"] == "Portal is slow"


def test_customer_internal_notes_ignored_on_incident_create(client, users, cust_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/incidents", headers=cust_headers,
                       json={"title": "Portal slow", "severity": "P3",
                             "internal_notes": "trying to smuggle this in"})
    assert resp.status_code == 201
    assert "internal_notes" not in resp.json()
