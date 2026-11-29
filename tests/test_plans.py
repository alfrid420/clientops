"""Plan tests: milestone dependencies, completion evidence, overdue
calculation, checklist toggling, and the pure logic functions."""
from datetime import date, timedelta

from conftest import make_milestone

from app.logic import milestone_can_complete, milestone_is_overdue, plan_progress


# --- pure logic -------------------------------------------------------------

def test_overdue_when_past_due_and_not_completed():
    assert milestone_is_overdue("in_progress", date.today() - timedelta(days=1)) is True


def test_not_overdue_when_completed_even_if_past_due():
    assert milestone_is_overdue("completed", date.today() - timedelta(days=30)) is False


def test_not_overdue_without_due_date():
    assert milestone_is_overdue("in_progress", None) is False


def test_not_overdue_when_due_today():
    assert milestone_is_overdue("in_progress", date.today()) is False


def test_dependency_blocks_completion():
    allowed, reason = milestone_can_complete("in_progress", "in_progress")
    assert allowed is False
    assert "dependency" in reason.lower()


def test_completion_allowed_when_dependency_done():
    allowed, _ = milestone_can_complete("in_progress", "completed")
    assert allowed is True


def test_completion_allowed_with_no_dependency():
    allowed, _ = milestone_can_complete("not_started", None)
    assert allowed is True


def test_already_completed_cannot_complete_again():
    allowed, _ = milestone_can_complete("completed", "completed")
    assert allowed is False


def test_plan_progress_counts():
    p = plan_progress([{"status": "completed"}, {"status": "in_progress"},
                       {"status": "blocked", "overdue": True}])
    assert p == {"total": 3, "completed": 1, "blocked": 1, "overdue": 1, "percent": 33}


def test_plan_progress_empty():
    assert plan_progress([])["percent"] == 0


# --- API ---------------------------------------------------------------------

def test_create_milestone_ok(client, users, admin_headers):
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/milestones",
                       headers=admin_headers,
                       json={"title": "Integration testing", "phase": "integration",
                             "due_date": str(date.today() + timedelta(days=7))})
    assert resp.status_code == 201
    assert resp.json()["title"] == "Integration testing"
    assert resp.json()["overdue"] is False


def test_milestone_with_cross_workspace_dependency_rejected(client, session, users, admin_headers):
    other = make_milestone(session, users["ws2"], title="Other tenant milestone")
    resp = client.post(f"/api/workspaces/{users['ws1'].id}/milestones",
                       headers=admin_headers,
                       json={"title": "Bad dep", "depends_on_id": other.id})
    assert resp.status_code == 400


def test_complete_blocked_by_dependency(client, session, users, admin_headers):
    dep = make_milestone(session, users["ws1"], title="Config", status="in_progress", order=1)
    m = make_milestone(session, users["ws1"], title="Integration", status="in_progress",
                       depends_on_id=dep.id, order=2)
    resp = client.patch(
        f"/api/workspaces/{users['ws1'].id}/milestones/{m.id}",
        headers=admin_headers, json={"status": "completed", "evidence": "tests passed"})
    assert resp.status_code == 409
    assert "dependency" in resp.json()["detail"].lower()


def test_complete_after_dependency_done(client, session, users, admin_headers):
    dep = make_milestone(session, users["ws1"], title="Config", status="in_progress", order=1)
    m = make_milestone(session, users["ws1"], title="Integration", status="in_progress",
                       depends_on_id=dep.id, order=2)
    r1 = client.patch(f"/api/workspaces/{users['ws1'].id}/milestones/{dep.id}",
                      headers=admin_headers,
                      json={"status": "completed", "evidence": "SSO works for test user"})
    assert r1.status_code == 200
    r2 = client.patch(f"/api/workspaces/{users['ws1'].id}/milestones/{m.id}",
                      headers=admin_headers,
                      json={"status": "completed", "evidence": "Invoice flowed end-to-end"})
    assert r2.status_code == 200
    assert r2.json()["status"] == "completed"
    assert r2.json()["evidence"] == "Invoice flowed end-to-end"


def test_complete_requires_evidence(client, session, users, admin_headers):
    m = make_milestone(session, users["ws1"], title="Kickoff", status="in_progress")
    resp = client.patch(f"/api/workspaces/{users['ws1'].id}/milestones/{m.id}",
                        headers=admin_headers, json={"status": "completed"})
    assert resp.status_code == 400
    assert "evidence" in resp.json()["detail"].lower()


def test_overdue_flag_in_list(client, session, users, admin_headers):
    make_milestone(session, users["ws1"], title="Late one", status="in_progress",
                   due=date.today() - timedelta(days=3))
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/milestones", headers=admin_headers)
    assert resp.status_code == 200
    assert resp.json()[0]["overdue"] is True


def test_checklist_add_and_toggle(client, session, users, admin_headers):
    m = make_milestone(session, users["ws1"], title="Config")
    r = client.post(f"/api/workspaces/{users['ws1'].id}/milestones/{m.id}/checklist",
                    headers=admin_headers, json={"title": "SSO test user signs in"})
    assert r.status_code == 201
    item_id = r.json()["id"]
    assert r.json()["done"] is False
    r2 = client.patch(
        f"/api/workspaces/{users['ws1'].id}/milestones/{m.id}/checklist/{item_id}",
        headers=admin_headers)
    assert r2.status_code == 200
    assert r2.json()["done"] is True
    r3 = client.get(f"/api/workspaces/{users['ws1'].id}/milestones", headers=admin_headers)
    assert r3.json()[0]["checklist"][0]["done"] is True


def test_customer_can_read_own_plan(client, session, users, cust_headers):
    make_milestone(session, users["ws1"], title="Kickoff")
    resp = client.get(f"/api/workspaces/{users['ws1'].id}/milestones", headers=cust_headers)
    assert resp.status_code == 200
    assert len(resp.json()) == 1


def test_invalid_milestone_status_rejected(client, session, users, admin_headers):
    m = make_milestone(session, users["ws1"])
    resp = client.patch(f"/api/workspaces/{users['ws1'].id}/milestones/{m.id}",
                        headers=admin_headers, json={"status": "flying"})
    assert resp.status_code == 422
