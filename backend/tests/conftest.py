# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Test fixtures: in-memory SQLite DB + FastAPI TestClient with auth helpers.

SQLite is close enough for these tests (it even honours the partial unique
index thanks to sqlite_where); production runs PostgreSQL.
"""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Equipment, FailureType, Line, Project, User, UserRole
from app.security import create_access_token, hash_password


@pytest.fixture(autouse=True)
def _reset_rate_limits():
    """Clear rate-limit counters between tests.

    Deliberately clearing rather than disabling: the limiter stays live, so a
    test that accidentally exceeds a real limit fails loudly instead of the
    protection being switched off everywhere. The counters are process-global,
    so without this, requests from one test would count against the next —
    every test file shares the TestClient's single client address.
    """
    from app.ratelimit import limiter

    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, expire_on_commit=False)
    session = TestingSession()
    # Failure-type categories are DB-managed (admin CRUD); seed the ones tests use.
    session.add_all([FailureType(name=n) for n in ("Mechanical", "Electrical", "Other")])
    session.commit()
    yield session
    session.close()
    engine.dispose()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    # NB: plain TestClient (no `with`) so the app lifespan (kpi_weekly refresh
    # loop, which needs PostgreSQL) never starts during tests.
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def technician(db_session) -> User:
    user = User(
        full_name="Tech One",
        email="tech@test.com",
        password_hash=hash_password("secret1"),
        role=UserRole.technician,
    )
    db_session.add(user)
    db_session.commit()
    return user


@pytest.fixture()
def auth_headers(technician) -> dict:
    return {"Authorization": f"Bearer {create_access_token(technician.id, technician.role.value)}"}


@pytest.fixture()
def machine(db_session) -> Equipment:
    project = Project(name="VW270")
    db_session.add(project)
    db_session.flush()
    line = Line(name="Line 1", project_id=project.id)
    db_session.add(line)
    db_session.flush()
    eq = Equipment(name="CRIMPMATIC 07", line_id=line.id, n_shift=3, h_shift=7.67)
    db_session.add(eq)
    db_session.commit()
    return eq
