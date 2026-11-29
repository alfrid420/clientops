"""ClientOps settings.

DATABASE_URL defaults to a local SQLite file. Set it to a Postgres URL
to switch databases — no code change needed.
"""
import base64
import hashlib
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

DATABASE_URL = os.environ.get(
    "DATABASE_URL", f"sqlite:///{BASE_DIR / 'clientops.db'}"
)

# JWT secret — set CLIENTOPS_SECRET_KEY in production. The dev default is
# only for local use; never ship a real deployment with it.
SECRET_KEY = os.environ.get("CLIENTOPS_SECRET_KEY", "dev-only-secret-change-me")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60  # short-lived access tokens

# Login rate limiting: failed attempts per email before a temporary lock.
LOGIN_MAX_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 300

# Fernet key for config-register secret values at rest. Derived from the
# JWT secret when CLIENTOPS_FERNET_KEY is not set explicitly.
FERNET_KEY = os.environ.get("CLIENTOPS_FERNET_KEY")
if not FERNET_KEY:
    digest = hashlib.sha256(f"clientops-fernet:{SECRET_KEY}".encode()).digest()
    FERNET_KEY = base64.urlsafe_b64encode(digest).decode()

# Escalation routing: severity -> (team, response SLA in minutes).
# P1 auto-escalates on creation; P2 auto-escalates on creation; P3/P4
# escalate only when a staff member raises them manually.
ESCALATION_RULES = {
    "P1": {"team": "Incident Response", "sla_minutes": 30, "auto": True},
    "P2": {"team": "Support Engineering", "sla_minutes": 240, "auto": True},
    "P3": {"team": "Support", "sla_minutes": 1440, "auto": False},
    "P4": {"team": "Support Queue", "sla_minutes": 4320, "auto": False},
}

# Live ecosystem endpoints ClientOps checks (real HTTP requests, cached).
# These are the OTHER projects' public URLs — ClientOps never claims a
# connection it does not have; each check reports its real outcome.
ECOSYSTEM_SERVICES = [
    ("OpsBridge", "https://opsbridge-orpin.vercel.app"),
    ("OpsBridge API", "https://opsbridge-api-ad4b.onrender.com/health"),
    ("IntegrationHub", "https://integrationhub-bay.vercel.app"),
    ("IntegrationHub API", "https://integrationhub-api-o7vg.onrender.com/health"),
    ("QualityGate", "https://qualitygate-ej32.onrender.com"),
    ("ShipOps", "https://shipops.vercel.app"),
]
ECOSYSTEM_CACHE_SECONDS = 60
ECOSYSTEM_TIMEOUT_SECONDS = 5.0
