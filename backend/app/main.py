"""ClientOps API — customer implementation + support portal.

What is REAL here: workspaces, plans, config register (with encrypted +
masked secrets), incidents with escalation routing, KB search, comms log,
health scoring, handover generation, RBAC/tenant isolation, and live
HTTP health checks of the other ecosystem projects.
What is DEMO DATA: the seeded tenants (Northwind Traders etc.) are
fictional. What is NOT a live integration: ClientOps does not write to
OpsBridge or IntegrationHub — the ecosystem panel only READS their
public pages/health endpoints, and says so.
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, engine
from .routers import auth, comms, config_entries, ecosystem, incidents, kb, plans, workspaces

app = FastAPI(
    title="ClientOps",
    description="Customer implementation + support portal: onboarding workspaces, plans, config register, incidents, KB, handover.",
    version="1.0.0",
)

# CORS: the React dev server and the deployed frontend on Vercel call
# this API. The Vercel production domain must be listed here or browsers
# block every API call ("Failed to fetch").
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://clientops.vercel.app",
    ],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(workspaces.router)
app.include_router(plans.router)
app.include_router(config_entries.router)
app.include_router(incidents.router)
app.include_router(kb.router)
app.include_router(comms.router)
app.include_router(ecosystem.router)


@app.on_event("startup")
def on_startup():
    Base.metadata.create_all(bind=engine)
    # Demo seeding: on a fresh (empty) database, create demo users and
    # tenants. Idempotent — seed_demo() no-ops when users already exist.
    # A seed failure must never block startup.
    try:
        from app.database import SessionLocal
        from app.models import User
        from seed import seed_demo

        db = SessionLocal()
        try:
            if db.query(User).count() == 0:
                seed_demo(db)
        finally:
            db.close()
    except Exception as exc:  # noqa: BLE001 - demo seeding is best-effort
        print(f"Demo seeding skipped: {exc}")


@app.get("/health")
def health():
    return {"status": "ok", "service": "clientops"}


@app.get("/")
def root():
    return {
        "service": "ClientOps",
        "docs": "/docs",
        "health": "/health",
    }
