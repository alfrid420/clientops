"""Incident tests: lifecycle, auto-escalation, manual escalation,
resolution rules, timeline visibility, and the pure escalation logic."""
from datetime import datetime, timedelta, timezone

from conftest import make_incident

from app.logic import escalation_due, escalation_for_severity, escalation_is_overdue

RULES = {"P1": {"team": "Incident Response", "sla_minutes": 30, "auto": True},
         "P2": {"team": "Support Engineering", "sla_minutes": 240, "auto": True},
         "P3": {"team": "Support", "sla_minutes": 1440, "auto": False}}


def test_escalation_rule_lookup():
    r = escalation_for_severity("P1", RULES)
    assert r == {"team": "Incident Response", "sla_minutes": 30, "auto": True}
    assert escalation_for_severity("P9", RULES) is None


def test_escalation_due_adds_sla():
    now = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
    assert escalation_due(now, 30) == datetime(2026, 11, 29, 10, 30, tzinfo=timezone.utc)


def test_escalation_overdue_only_while_unresolved():
    due = datetime.now(timezone.utc) - timedelta(minutes=5)
    assert escalation_is_overdue(due, "open") is True
    assert escalation_is_overdue(due, "resolved") is False
    assert escalation_is_overdue(None, "open") is False


def test_p1_auto_escalates_on_create(client, users, admin_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/incidents",
                       headers=admin_headers,
                       json={"title": "Invoices stopped", "severity": "P1",
                             "impact": "Billing blind"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["escalated_to"] == "Incident Response"
    assert body["escalation_due"] is not None
    kinds = [e["kind"] for e in body["events"]]
    assert "escalation" in kinds


def test_p2_auto_escalates_to_support_engineering(client, users, admin_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/incidents",
                       headers=admin_headers,
                       json={"title": "Sync delayed", "severity": "P2"})
    assert resp.status_code == 201
    assert resp.json()["escalated_to"] == "Support Engineering"


def test_p3_does_not_auto_escalate(client, users, admin_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/incidents",
                       headers=admin_headers,
                       json={"title": "Minor UI glitch", "severity": "P3"})
    assert resp.status_code == 201
    assert resp.json()["escalated_to"] is None


def test_manual_escalation_sets_team_and_sla(client, session, users, admin_headers):
    inc = make_incident(session, users["ws1"], severity="P3")
    resp = client.post(
        f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}/escalate",
        headers=admin_headers, json={"team": "Support Engineering", "note": "customer impact growing"})
    assert resp.status_code == 200
    assert resp.json()["escalated_to"] == "Support Engineering"
    assert resp.json()["escalation_due"] is not None


def test_manual_escalation_defaults_to_rule_team(client, session, users, admin_headers):
    inc = make_incident(session, users["ws1"], severity="P3")
    resp = client.post(
        f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}/escalate",
        headers=admin_headers, json={})
    assert resp.status_code == 200
    assert resp.json()["escalated_to"] == "Support"


def test_cannot_escalate_resolved_incident(client, session, users, admin_headers):
    inc = make_incident(session, users["ws1"], severity="P3", status="resolved")
    resp = client.post(
        f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}/escalate",
        headers=admin_headers, json={})
    assert resp.status_code == 409


def test_resolve_requires_resolution_note(client, session, users, admin_headers):
    inc = make_incident(session, users["ws1"])
    resp = client.patch(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}",
                        headers=admin_headers, json={"status": "resolved"})
    assert resp.status_code == 400


def test_resolve_with_note_sets_resolved_at(client, session, users, admin_headers):
    inc = make_incident(session, users["ws1"])
    resp = client.patch(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}",
                        headers=admin_headers,
                        json={"status": "resolved", "resolution": "Key rotated, events replayed."})
    assert resp.status_code == 200
    assert resp.json()["status"] == "resolved"
    assert resp.json()["resolved_at"] is not None


def test_invalid_severity_rejected(client, users, admin_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/incidents",
                       headers=admin_headers,
                       json={"title": "Bad", "severity": "P9"})
    assert resp.status_code == 422


def test_internal_timeline_events_hidden_from_customer(client, session, users,
                                                      admin_headers, cust_headers):
    inc = make_incident(session, users["ws1"])
    client.post(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}/events",
                headers=admin_headers,
                json={"message": "Internal: key expired, vendor fault.",
                      "kind": "note", "visible_to_customer": False})
    client.post(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}/events",
                headers=admin_headers,
                json={"message": "Workaround in place for you.",
                      "kind": "note", "visible_to_customer": True})
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}",
                      headers=cust_headers)
    assert resp.status_code == 200
    messages = [e["message"] for e in resp.json()["events"]]
    assert "Workaround in place for you." in messages
    assert "Internal: key expired, vendor fault." not in messages


def test_staff_sees_internal_timeline_events(client, session, users, admin_headers):
    inc = make_incident(session, users["ws1"])
    client.post(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}/events",
                headers=admin_headers,
                json={"message": "Internal only.", "kind": "note",
                      "visible_to_customer": False})
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}",
                      headers=admin_headers)
    messages = [e["message"] for e in resp.json()["events"]]
    assert "Internal only." in messages


def test_status_change_adds_timeline_event(client, session, users, admin_headers):
    inc = make_incident(session, users["ws1"])
    client.patch(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}",
                 headers=admin_headers, json={"status": "investigating"})
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/incidents/{inc.id}",
                      headers=admin_headers)
    assert any("investigating" in e["message"] for e in resp.json()["events"])
