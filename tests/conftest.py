"""Test setup: temp SQLite DB, app with overridden get_db, auth helpers."""
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.auth import hash_password  # noqa: E402
from app.database import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402

# Speed up the suite: bcrypt at 4 rounds in tests only (production keeps
# the passlib default). hash_password looks the context up at call time,
# so patching the module global is enough.
import app.auth as _auth_module  # noqa: E402
from passlib.context import CryptContext as _CryptContext  # noqa: E402
_auth_module.pwd_context = _CryptContext(schemes=["bcrypt"], deprecated="auto",
                                         bcrypt__rounds=4)
from app.models import ConfigEntry, Incident, KBArticle, Milestone, User, Workspace  # noqa: E402
from app.security import encrypt_value  # noqa: E402


@pytest.fixture()
def db_path(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture()
def engine(db_path):
    eng = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session(engine):
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    sess = TestingSession()
    yield sess
    sess.close()


@pytest.fixture()
def client(engine):
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def _override():
        sess = TestingSession()
        try:
            yield sess
        finally:
            sess.close()

    app.dependency_overrides[get_db] = _override
    # Plain TestClient (no context manager) so startup events do NOT run.
    c = TestClient(app, raise_server_exceptions=False)
    yield c
    app.dependency_overrides.clear()


def make_user(session, email, role="admin", password="demo1234", workspace_id=None):
    user = User(email=email, name=email.split("@")[0], role=role,
                password_hash=hash_password(password), workspace_id=workspace_id)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def make_workspace(session, company="Northwind Traders", status="configuring"):
    ws = Workspace(company=company, industry="Retail", contact_name="Nina",
                   contact_email="nina@example.com", plan="Standard",
                   status=status, target_go_live=date.today() + timedelta(days=20))
    session.add(ws)
    session.commit()
    session.refresh(ws)
    return ws


def make_milestone(session, ws, title="Kickoff", status="not_started",
                   due=None, depends_on_id=None, order=1, evidence=None):
    m = Milestone(workspace_id=ws.id, title=title, status=status,
                  due_date=due if due is not None else date.today() + timedelta(days=5),
                  depends_on_id=depends_on_id, order=order, evidence=evidence)
    session.add(m)
    session.commit()
    session.refresh(m)
    return m


def make_incident(session, ws, title="Sync stopped", severity="P3", status="open"):
    inc = Incident(workspace_id=ws.id, title=title, severity=severity, status=status,
                   customer_message="Something is wrong.", internal_notes="secret internal")
    session.add(inc)
    session.commit()
    session.refresh(inc)
    return inc


@pytest.fixture()
def users(session):
    ws1 = make_workspace(session, "Northwind Traders")
    ws2 = make_workspace(session, "Acme Retail")
    return {
        "admin": make_user(session, "admin@clientops.demo", "admin"),
        "implementer": make_user(session, "implementer@clientops.demo", "implementer"),
        "customer_nw": make_user(session, "customer@clientops.demo", "customer", workspace_id=ws1.id),
        "customer_acme": make_user(session, "customer-acme@clientops.demo", "customer", workspace_id=ws2.id),
        "ws1": ws1,
        "ws2": ws2,
    }


def auth_headers(client, email, password="demo1234"):
    resp = client.post("/api/auth/login", json={"email": email, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


@pytest.fixture()
def admin_headers(client, users):
    return auth_headers(client, "admin@clientops.demo")


@pytest.fixture()
def impl_headers(client, users):
    return auth_headers(client, "implementer@clientops.demo")


@pytest.fixture()
def cust_headers(client, users):
    return auth_headers(client, "customer@clientops.demo")


@pytest.fixture()
def cust_acme_headers(client, users):
    return auth_headers(client, "customer-acme@clientops.demo")
