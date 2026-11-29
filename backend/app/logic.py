"""Pure business logic — no FastAPI, no DB session — so it is unit-testable.

Covered here:
- milestone dependency + overdue rules
- escalation routing (severity -> team + response SLA)
- customer-health scoring
- handover summary generation (markdown + structured data)
"""
from datetime import date, datetime, timedelta, timezone


def milestone_is_overdue(status: str, due_date, today: date | None = None) -> bool:
    """A milestone is overdue when it has a due date in the past and is
    not completed. Completed milestones are never overdue."""
    if status == "completed" or due_date is None:
        return False
    today = today or date.today()
    return due_date < today


def milestone_can_complete(status: str, dependency_status: str | None) -> tuple[bool, str]:
    """A milestone may only complete once its dependency (if any) is
    completed. Returns (allowed, reason)."""
    if dependency_status is not None and dependency_status != "completed":
        return False, "Blocked: dependency milestone is not completed yet"
    if status == "completed":
        return False, "Milestone is already completed"
    return True, ""


def plan_progress(milestones: list[dict]) -> dict:
    """Completion % + counts for a workspace's plan."""
    total = len(milestones)
    done = sum(1 for m in milestones if m["status"] == "completed")
    blocked = sum(1 for m in milestones if m["status"] == "blocked")
    overdue = sum(1 for m in milestones if m.get("overdue"))
    pct = round(100 * done / total) if total else 0
    return {"total": total, "completed": done, "blocked": blocked,
            "overdue": overdue, "percent": pct}


def escalation_for_severity(severity: str, rules: dict) -> dict | None:
    """Look up the routing rule for a severity. Returns None when the
    severity has no rule (caller treats that as an error)."""
    rule = rules.get(severity)
    if not rule:
        return None
    return {"team": rule["team"], "sla_minutes": rule["sla_minutes"],
            "auto": bool(rule.get("auto"))}


def escalation_due(created_at: datetime, sla_minutes: int) -> datetime:
    return created_at + timedelta(minutes=sla_minutes)


def escalation_is_overdue(escalation_due_at, status: str, now: datetime | None = None) -> bool:
    """An escalation is overdue only while the incident is still open
    (unresolved) and the response deadline has passed."""
    if escalation_due_at is None or status in ("resolved", "closed"):
        return False
    now = now or datetime.now(timezone.utc)
    if escalation_due_at.tzinfo is None:
        escalation_due_at = escalation_due_at.replace(tzinfo=timezone.utc)
    return now > escalation_due_at


def health_score(progress_pct: int, open_critical: int, overdue: int) -> tuple[str, int]:
    """Customer health: Green / Amber / Red + a 0-100 score.

    Red: any open P1/P2 incident, or 3+ overdue milestones.
    Amber: any overdue milestone, or progress below 50% with the target
    date near. Otherwise Green.
    """
    score = progress_pct
    if open_critical > 0:
        return "Red", max(0, score - 40)
    if overdue >= 3:
        return "Red", max(0, score - 30)
    if overdue > 0:
        return "Amber", max(0, score - 15)
    if progress_pct < 50:
        return "Amber", score
    return "Green", score


def build_handover(workspace: dict, milestones: list[dict], incidents: list[dict],
                   config_count: int, comms_count: int) -> dict:
    """Generate the go-live + support handover summary. Pure function so
    the export is exactly reproducible and testable."""
    progress = plan_progress(milestones)
    open_inc = [i for i in incidents if i["status"] not in ("resolved", "closed")]
    resolved_inc = [i for i in incidents if i["status"] in ("resolved", "closed")]
    lines = [
        f"# Go-live & support handover — {workspace['company']}",
        "",
        f"**Plan:** {workspace.get('plan', '')} | **Status:** {workspace.get('status', '')} | "
        f"**Target go-live:** {workspace.get('target_go_live') or 'not set'}",
        f"**Owner (implementer):** {workspace.get('owner') or 'unassigned'}",
        "",
        "## Implementation progress",
        f"- {progress['completed']} of {progress['total']} milestones complete "
        f"({progress['percent']}%) — {progress['blocked']} blocked, {progress['overdue']} overdue",
    ]
    for m in milestones:
        mark = "✓" if m["status"] == "completed" else ("!" if m.get("overdue") else "•")
        lines.append(f"- [{mark}] {m['title']} — {m['status']}"
                     + (f" (due {m.get('due_date')})" if m.get("due_date") else ""))
        if m.get("evidence"):
            lines.append(f"  - Evidence: {m['evidence']}")
    lines += [
        "",
        "## Incidents",
        f"- {len(resolved_inc)} resolved, {len(open_inc)} still open",
    ]
    for i in incidents:
        lines.append(f"- [{i['severity']}] {i['title']} — {i['status']}"
                     + (f" — resolution: {i.get('resolution')}" if i.get("resolution") else ""))
    lines += [
        "",
        "## Configuration & communication",
        f"- {config_count} configuration entries registered (secrets masked, never exported)",
        f"- {comms_count} communication log entries (status updates, decisions, blockers)",
        "",
        "## Support handover",
        "- Support team: see open incidents above and the knowledge base runbooks.",
        "- Customer contact: "
        f"{workspace.get('contact_name', '')} <{workspace.get('contact_email', '')}>",
        "- This summary was generated by ClientOps from live workspace data.",
    ]
    markdown = "\n".join(lines)
    return {
        "workspace_id": workspace["id"],
        "company": workspace["company"],
        "status": workspace.get("status"),
        "target_go_live": str(workspace.get("target_go_live") or ""),
        "progress": progress,
        "incidents_open": len(open_inc),
        "incidents_resolved": len(resolved_inc),
        "config_entries": config_count,
        "communications": comms_count,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "markdown": markdown,
    }
