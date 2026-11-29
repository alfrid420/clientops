"""Seed demo data for ClientOps.

Seeded (all clearly fictional, labelled "Demo data" in the UI):
- 4 demo users (password demo1234 for all)
- 3 customer workspaces: Northwind Traders (mid-onboarding, the demo
  tenant), Acme Retail (live, one overdue milestone), Globex Logistics
  (just kicked off)
- Implementation plans with milestones, dependencies, checklists and
  completion evidence; a configuration register with masked secrets;
  incidents (one resolved P1 with a full timeline + runbook link, one
  open P2, one open P3); a knowledge base with real troubleshooting
  articles and runbooks; a communication log (decisions, blockers,
  assumptions, status updates); escalation routing rules.

Deliberately NOT seeded: any claim of a live connection to OpsBridge /
IntegrationHub. Ecosystem status is checked live at request time.
"""
from datetime import date, datetime, timedelta, timezone

from app.auth import hash_password
from app.config import ESCALATION_RULES
from app.models import (
    ChecklistItem,
    Communication,
    ConfigEntry,
    EscalationRule,
    Incident,
    IncidentEvent,
    KBArticle,
    Milestone,
    User,
    Workspace,
)
from app.security import encrypt_value

DEMO_PASSWORD = "demo1234"

USERS = [
    ("admin@clientops.demo", "Ada Admin", "admin", None),
    ("implementer@clientops.demo", "Iris Implementer", "implementer", None),
    ("customer@clientops.demo", "Nina Northwind", "customer", "Northwind Traders"),
    ("customer-acme@clientops.demo", "Amit Acme", "customer", "Acme Retail"),
]

KB_ARTICLES = [
    {
        "title": "Invoice sync failure — runbook",
        "category": "Runbooks",
        "tags": "invoice, sync, integration, P1",
        "is_runbook": True,
        "body": (
            "Symptom: invoices created in the customer billing system do not appear in "
            "OpsBridge within 15 minutes.\n\n"
            "1. Check the IntegrationHub delivery log for the invoice event — look for a "
            "failed delivery to the CRM destination.\n"
            "2. If the destination returned 5xx, confirm the retry queue: IntegrationHub "
            "retries 5 times, then moves the event to the dead-letter queue.\n"
            "3. Verify the API key in the ClientOps configuration register has not expired "
            "(keys rotate every 90 days).\n"
            "4. Replay the event from the dead-letter queue and confirm delivery.\n"
            "5. If the payload was rejected (4xx), compare the field mapping against the "
            "integration spec — a renamed field is the usual cause.\n\n"
            "Escalate to Support Engineering if the queue is not draining within 30 minutes."
        ),
    },
    {
        "title": "Setting up SSO (SAML) for your workspace",
        "category": "Configuration",
        "tags": "sso, saml, login, security",
        "is_runbook": False,
        "body": (
            "1. Send your identity provider's metadata URL to your implementer.\n"
            "2. We register the SAML entity ID in the configuration register — the secret "
            "certificate is stored encrypted and is never shown in the portal.\n"
            "3. Test with one user account before rolling out to the whole team.\n"
            "4. Keep a password login available for one admin account as a fallback.\n\n"
            "Acceptance criteria: a test user signs in with SSO and lands on their own "
            "workspace only."
        ),
    },
    {
        "title": "Webhook deliveries are retrying — what to check",
        "category": "Troubleshooting",
        "tags": "webhook, retry, integration",
        "is_runbook": False,
        "body": (
            "Retries usually mean the receiving system is slow or returning errors.\n"
            "Check: (1) the destination URL in the configuration register, "
            "(2) whether the destination was down during the delivery window, "
            "(3) the last error in the IntegrationHub delivery log. "
            "Do not change the webhook secret while deliveries are in flight — "
            "rotate it only after the queue has drained."
        ),
    },
    {
        "title": "Rotating an API key without downtime",
        "category": "Configuration",
        "tags": "api key, secret, rotation",
        "is_runbook": True,
        "body": (
            "1. Generate the new key in the vendor console.\n"
            "2. Add it as a second key in the configuration register (rotate, don't delete).\n"
            "3. Confirm one successful call with the new key.\n"
            "4. Remove the old key and confirm traffic continues.\n\n"
            "ClientOps never displays a secret value — the register shows a masked "
            "preview only, even to admins."
        ),
    },
    {
        "title": "CSV import format for customer data",
        "category": "How-to",
        "tags": "csv, import, data migration",
        "is_runbook": False,
        "body": (
            "Required columns: customer_id, company, contact_email. Optional: industry, "
            "plan. Dates must be ISO (YYYY-MM-DD). Rows with a missing contact_email are "
            "rejected and listed in the import report — fix and re-import only the "
            "rejected rows."
        ),
    },
    {
        "title": "Integration stalls during testing — first checks",
        "category": "Troubleshooting",
        "tags": "integration, testing, stall",
        "is_runbook": False,
        "body": (
            "1. Confirm the integration test milestone's checklist is complete — "
            "especially the 'test event delivered end-to-end' item.\n"
            "2. Check the configuration register: endpoint, mapping version, and whether "
            "the test API key differs from production.\n"
            "3. Look for a recent configuration change in the audit log.\n"
            "4. If the stall started after a deploy, ask Support Engineering to check the "
            "ShipOps release history for that window."
        ),
    },
    {
        "title": "What 'go-live readiness' actually checks",
        "category": "How-to",
        "tags": "go-live, readiness, checklist",
        "is_runbook": False,
        "body": (
            "Go-live readiness is a checklist, not a feeling: all milestones complete, "
            "no open P1/P2 incidents, the support handover summary generated and "
            "shared, and the customer contact confirmed. ClientOps blocks the "
            "go-live milestone until its dependencies are complete."
        ),
    },
]


def seed_demo(db):
    if db.query(User).count() > 0:
        return
    today = date.today()
    now = datetime.now(timezone.utc)

    for severity, rule in ESCALATION_RULES.items():
        db.add(EscalationRule(severity=severity, team=rule["team"],
                              sla_minutes=rule["sla_minutes"], auto_escalate=rule["auto"]))

    for a in KB_ARTICLES:
        db.add(KBArticle(title=a["title"], body=a["body"], category=a["category"],
                         tags=a["tags"], is_runbook=a["is_runbook"]))

    # --- Workspaces -------------------------------------------------------
    nw = Workspace(company="Northwind Traders", industry="Wholesale distribution",
                   contact_name="Nina Northwind", contact_email="nina@northwind.example",
                   plan="Professional", status="configuring", owner="Iris Implementer",
                   target_go_live=today + timedelta(days=21), is_demo=True,
                   notes="Key account. CFO wants weekly status updates on Fridays.")
    acme = Workspace(company="Acme Retail", industry="Retail",
                     contact_name="Amit Acme", contact_email="amit@acme.example",
                     plan="Standard", status="live", owner="Iris Implementer",
                     target_go_live=today - timedelta(days=40), is_demo=True,
                     notes="Live since last month. One overdue migration milestone.")
    globex = Workspace(company="Globex Logistics", industry="Logistics",
                       contact_name="Grace Globex", contact_email="grace@globex.example",
                       plan="Professional", status="kickoff", owner="Iris Implementer",
                       target_go_live=today + timedelta(days=45), is_demo=True)
    db.add_all([nw, acme, globex])
    db.flush()

    for email, name, role, company in USERS:
        ws_id = None
        if company == "Northwind Traders":
            ws_id = nw.id
        elif company == "Acme Retail":
            ws_id = acme.id
        db.add(User(email=email, name=name, role=role,
                    password_hash=hash_password(DEMO_PASSWORD), workspace_id=ws_id))

    # --- Northwind plan ----------------------------------------------------
    def milestone(ws, title, phase, order, status, due, dep=None, desc="", ac="",
                  evidence=None, completed_days_ago=None):
        m = Milestone(workspace_id=ws.id, title=title, phase=phase, order=order,
                      status=status, due_date=due, depends_on_id=dep.id if dep else None,
                      description=desc, acceptance_criteria=ac, evidence=evidence,
                      completed_at=(now - timedelta(days=completed_days_ago))
                      if completed_days_ago else None)
        db.add(m)
        db.flush()
        return m

    m1 = milestone(nw, "Kickoff & discovery", "kickoff", 1, "completed",
                   today - timedelta(days=28), desc="Kickoff workshop and requirements discovery.",
                   ac="Signed-off requirements doc; stakeholders named; success criteria agreed.",
                   evidence="Kickoff notes signed off by Nina Northwind (see comms log).",
                   completed_days_ago=26)
    m2 = milestone(nw, "Requirements & acceptance criteria", "kickoff", 2, "completed",
                   today - timedelta(days=21), dep=m1,
                   desc="Business requirements and acceptance criteria for every milestone.",
                   ac="Every milestone has written acceptance criteria; assumptions logged.",
                   evidence="Requirements v1.2 approved by customer contact.",
                   completed_days_ago=20)
    m3 = milestone(nw, "Configuration & SSO setup", "configuration", 3, "in_progress",
                   today + timedelta(days=4), dep=m2,
                   desc="Configure workspace, SSO, and integration endpoints.",
                   ac="SSO sign-in works for a test user; config register complete; secrets masked.")
    m4 = milestone(nw, "Integration testing", "integration", 4, "not_started",
                   today + timedelta(days=11), dep=m3,
                   desc="End-to-end test of invoice sync via IntegrationHub.",
                   ac="Test invoice flows end-to-end; retries and dead-letter verified.")
    m5 = milestone(nw, "Training & enablement", "training", 5, "not_started",
                   today + timedelta(days=16), dep=m4,
                   desc="Train the customer team on the portal and runbooks.",
                   ac="Two training sessions delivered; KB articles shared; quiz passed.")
    m6 = milestone(nw, "Go-live readiness & handover", "go_live", 6, "not_started",
                   today + timedelta(days=21), dep=m5,
                   desc="Readiness checklist, go-live, and support handover summary.",
                   ac="Readiness checklist 100%; handover summary generated; support team briefed.")

    for title, done, owner in [
        ("SSO test user signs in", True, "Iris Implementer"),
        ("API endpoint registered", True, "Iris Implementer"),
        ("Webhook secret rotated and masked", False, "Iris Implementer"),
        ("Customer admin trained on config register", False, "Nina Northwind"),
    ]:
        db.add(ChecklistItem(milestone_id=m3.id, title=title, done=done, owner=owner))
    for title in ["Test invoice delivered end-to-end", "Retry + dead-letter verified",
                  "Mapping reviewed with customer"]:
        db.add(ChecklistItem(milestone_id=m4.id, title=title, done=False,
                             owner="Iris Implementer"))
    for title in ["Readiness checklist 100%", "Handover summary generated",
                  "Support team briefed"]:
        db.add(ChecklistItem(milestone_id=m6.id, title=title, done=False,
                             owner="Iris Implementer"))

    # --- Acme plan (one overdue milestone) ---------------------------------
    a1 = milestone(acme, "Kickoff & discovery", "kickoff", 1, "completed",
                   today - timedelta(days=60),
                   evidence="Kickoff completed.", completed_days_ago=58)
    a2 = milestone(acme, "Configuration", "configuration", 2, "completed",
                   today - timedelta(days=50), dep=a1,
                   evidence="Config register complete.", completed_days_ago=48)
    a3 = milestone(acme, "Data migration validation", "integration", 3, "in_progress",
                   today - timedelta(days=5), dep=a2,
                   desc="Validate the migrated customer records.",
                   ac="Fewer than 1% rejected rows; all re-imported.")
    milestone(acme, "Go-live", "go_live", 4, "completed",
              today - timedelta(days=40), dep=a3,
              evidence="Went live; handover summary shared.", completed_days_ago=40)

    # --- Globex plan (just started) ----------------------------------------
    milestone(globex, "Kickoff & discovery", "kickoff", 1, "in_progress",
              today + timedelta(days=7),
              desc="Kickoff workshop scheduled.", ac="Stakeholders named.")

    # --- Config register (Northwind) ---------------------------------------
    for key, value, secret, cat, desc in [
        ("api_endpoint", "https://api.northwind.example/v1", False, "integration",
         "Northwind billing API base URL."),
        ("webhook_url", "https://hooks.northwind.example/invoices", False, "integration",
         "Invoice event webhook destination."),
        ("sso_entity_id", "northwind-saml-entity", False, "security", "SAML entity ID."),
        ("api_key", "sk-demo-northwind-9f27c1a4", True, "integration",
         "Billing API key. Demo value only — masked everywhere."),
        ("db_password", "demo-only-password-4821", True, "database",
         "Reporting DB password. Demo value only — masked everywhere."),
        ("smtp_password", "demo-only-smtp-7713", True, "notifications",
         "Notification mailbox password. Demo value only — masked everywhere."),
    ]:
        db.add(ConfigEntry(workspace_id=nw.id, key=key, value_enc=encrypt_value(value),
                           is_secret=secret, category=cat, description=desc,
                           updated_by="Iris Implementer"))
    db.add(ConfigEntry(workspace_id=acme.id, key="api_endpoint",
                       value_enc=encrypt_value("https://api.acme.example/v1"),
                       is_secret=False, category="integration",
                       description="Acme store API.", updated_by="Iris Implementer"))
    db.add(ConfigEntry(workspace_id=acme.id, key="api_key",
                       value_enc=encrypt_value("sk-demo-acme-55ab91c2"),
                       is_secret=True, category="integration",
                       description="Acme API key. Demo value only.",
                       updated_by="Iris Implementer"))

    # --- Incidents ----------------------------------------------------------
    db.flush()
    runbook = db.query(KBArticle).filter(KBArticle.title.like("Invoice sync%")).first()

    p1 = Incident(workspace_id=nw.id, title="Invoice sync stopped — no invoices in 2 hours",
                  severity="P1", impact="All new invoices missing from OpsBridge; billing team blind.",
                  affected_service="Invoice sync (IntegrationHub → OpsBridge)",
                  status="resolved", owner="Iris Implementer",
                  customer_message="Invoices stopped syncing for about 2 hours. We found the cause "
                                   "(an expired API key), fixed it, and all missing invoices have now synced.",
                  internal_notes="Root cause: billing API key expired (90-day rotation missed). "
                                 "Replayed 14 events from dead-letter queue. Added rotation reminder.",
                  workaround="Invoices were exported manually as CSV and imported by the billing team.",
                  resolution="Rotated the billing API key, replayed 14 dead-letter events, "
                             "confirmed end-to-end delivery. Rotation reminder added to the runbook.",
                  runbook_article_id=runbook.id if runbook else None,
                  escalated_to="Incident Response",
                  escalated_at=now - timedelta(days=9, hours=2),
                  escalation_due=now - timedelta(days=9, hours=1, minutes=30),
                  resolved_at=now - timedelta(days=9),
                  created_at=now - timedelta(days=9, hours=2))
    db.add(p1)
    db.flush()
    for author, kind, msg, visible, hrs_ago in [
        ("Nina Northwind", "status", "Invoices from this morning are not showing in the portal.", True, 50),
        ("ClientOps", "escalation",
         "Auto-escalated to Incident Response — response SLA 30 minutes (severity P1).", True, 50),
        ("Iris Implementer", "note",
         "Internal: delivery log shows 401s from the billing API — key looks expired.", False, 49),
        ("Iris Implementer", "status",
         "Workaround in place: manual CSV export while we rotate the key.", True, 48),
        ("Iris Implementer", "resolution",
         "Resolved: key rotated, 14 events replayed from the dead-letter queue, delivery confirmed.", True, 48),
    ]:
        db.add(IncidentEvent(incident_id=p1.id, author=author, kind=kind, message=msg,
                             visible_to_customer=visible,
                             created_at=now - timedelta(hours=hrs_ago)))
    db.add(Incident(workspace_id=nw.id,
                    title="SSO login slow for two users",
                    severity="P3", impact="Two users see 20s login times; others unaffected.",
                    affected_service="SSO (SAML)",
                    status="open", owner="Iris Implementer",
                    customer_message="We're looking into slow sign-in for two of your users.",
                    internal_notes="Suspect IdP latency for that site; checking with vendor.",
                    created_at=now - timedelta(days=2)))
    db.add(Incident(workspace_id=acme.id,
                    title="Nightly stock sync delayed 45 minutes",
                    severity="P2", impact="Stock levels stale until 03:45; no orders lost.",
                    affected_service="Stock sync",
                    status="investigating", owner="Iris Implementer",
                    customer_message="Last night's stock sync ran late. We're investigating with the vendor.",
                    internal_notes="Vendor maintenance window overlapped the sync job.",
                    escalated_to="Support Engineering",
                    escalated_at=now - timedelta(days=1),
                    escalation_due=now + timedelta(hours=3),
                    created_at=now - timedelta(days=1)))

    # --- Communications ------------------------------------------------------
    for ws, kind, title, body, author, days_ago, visible in [
        (nw, "meeting_note", "Kickoff workshop — notes",
         "Attendees: Nina, CFO, Iris. Agreed scope: invoice sync first, training in week 3. "
         "Decision: SSO via SAML. Assumption: Northwind provides a test IdP account by Friday.",
         "Iris Implementer", 26, True),
        (nw, "decision", "SSO via SAML (not OIDC)",
         "Customer's IdP supports SAML only. Accepted: SAML with a password fallback admin account.",
         "Iris Implementer", 24, True),
        (nw, "status_update", "Week 2 status: configuration in progress",
         "SSO test user signs in. API endpoint registered. Next: rotate the webhook secret, "
         "then start integration testing.", "Iris Implementer", 6, True),
        (nw, "blocker", "Webhook secret rotation waiting on customer",
         "Customer needs to approve the new webhook secret before we rotate. Asked Nina on Tuesday.",
         "Iris Implementer", 3, True),
        (nw, "assumption", "Invoice volume assumption",
         "Assuming ~400 invoices/day at go-live (from the discovery workshop). If volume doubles, "
         "revisit the sync schedule.", "Iris Implementer", 20, False),
        (acme, "status_update", "Go-live complete — support handover done",
         "Acme is live. Handover summary shared with Support. One item remains: data migration "
         "validation is overdue by 5 days.", "Iris Implementer", 40, True),
        (acme, "blocker", "Legacy export format mismatch",
         "Acme's legacy export uses a different date format. Mapping fix in progress.",
         "Iris Implementer", 12, True),
        (globex, "meeting_note", "Kickoff scheduled",
         "Kickoff workshop booked for next week. Stakeholders to be confirmed.",
         "Iris Implementer", 1, True),
    ]:
        db.add(Communication(workspace_id=ws.id, kind=kind, title=title, body=body,
                             author=author, visible_to_customer=visible,
                             created_at=now - timedelta(days=days_ago)))
    db.commit()
    print("Seeded ClientOps demo data: 4 users, 3 workspaces, plans, incidents, KB, comms.")
