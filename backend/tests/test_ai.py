# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""AI module tests — everything runs WITHOUT network: the LLM is monkeypatched,
the tools/retrieval/clustering/report layers are exercised against the in-memory
SQLite DB. The invariant under test: all numbers come from the platform, and the
system degrades gracefully when the LLM is absent.
"""
import json
from datetime import datetime, timedelta, timezone

import pytest

from app.ai import agent as agent_mod
from app.ai import llm as llm_mod
from app.ai import report as report_mod
from app.ai import retrieval
from app.ai.clustering import cluster_failure_modes
from app.ai.tools import execute_tool
from app.models import (
    Equipment,
    Intervention,
    InterventionKind,
    InterventionPart,
    InterventionStatus,
    Line,
    Project,
    User,
    UserRole,
)
from app.security import create_access_token, hash_password


@pytest.fixture(autouse=True)
def _fresh_rag_cache():
    """The RAG index cache is process-global; each test starts clean so a
    coincidentally equal fingerprint can never serve another test's corpus."""
    retrieval._cache = None
    yield
    retrieval._cache = None


@pytest.fixture()
def admin_headers(db_session) -> dict:
    admin = User(full_name="Admin", email="admin@test.com", password_hash=hash_password("secret1"), role=UserRole.admin)
    db_session.add(admin)
    db_session.commit()
    return {"Authorization": f"Bearer {create_access_token(admin.id, admin.role.value)}"}


@pytest.fixture()
def corpus(db_session, technician, machine):
    """Nine finished interventions with distinct failure themes + parts."""
    line = db_session.get(Line, machine.line_id)
    other = Equipment(name="LASER 02", line_id=line.id, n_shift=3, h_shift=8)
    db_session.add(other)
    db_session.flush()

    themes = [
        (machine.id, "Mechanical", "courroie cassée moteur bloqué", "changement courroie", "Courroie"),
        (machine.id, "Mechanical", "courroie usée vibration forte", "remplacement courroie et tension", "Courroie"),
        (machine.id, "Mechanical", "courroie déchirée arrêt moteur", "pose courroie neuve", "Courroie"),
        (other.id, "Electrical", "fusible grillé armoire électrique", "remplacement fusible", "Fusible"),
        (other.id, "Electrical", "court-circuit câble alimentation", "changement câble et fusible", "Fusible"),
        (other.id, "Electrical", "disjoncteur déclenché surcharge", "reset et contrôle charge", None),
        (machine.id, "Pneumatic", "fuite d'air vérin lent", "changement joint vérin", "Joint"),
        (machine.id, "Pneumatic", "pression basse compresseur", "réglage pression", None),
        (other.id, "Software / PLC", "erreur automate écran figé", "redémarrage automate", None),
    ]
    base = datetime.now(timezone.utc) - timedelta(days=30)
    for i, (eq_id, ftype, problem, action, part) in enumerate(themes):
        stop = base + timedelta(days=i * 3)
        iv = Intervention(
            equipment_id=eq_id,
            technician_id=technician.id,
            cw=stop.date().isocalendar().week,
            date=stop.date(),
            stop_time=stop,
            start_time=stop + timedelta(minutes=5),
            end_time=stop + timedelta(minutes=50),
            status=InterventionStatus.finished,
            kind=InterventionKind.corrective,
            problem_description=problem,
            action_taken=action,
            failure_type=ftype,
        )
        db_session.add(iv)
        db_session.flush()
        if part:
            db_session.add(InterventionPart(intervention_id=iv.id, part_name=part, quantity=1))
    db_session.commit()
    return machine


# ---------------------------------------------------------------- retrieval
def test_find_similar_surfaces_the_relevant_case(db_session, corpus, tmp_path, monkeypatch):
    monkeypatch.setattr(retrieval, "_index_path", lambda: str(tmp_path / "rag.joblib"))
    results = retrieval.find_similar(db_session, "courroie moteur cassé", top_k=3)
    assert results, "expected similar cases"
    # The belt ('courroie') cases must rank on top and carry the fixing action.
    assert "courroie" in results[0]["problem"]
    assert results[0]["action_taken"]
    assert results[0]["similarity"] > results[-1]["similarity"] or len(results) == 1


def test_index_refreshes_when_new_interventions_arrive(db_session, corpus, technician, tmp_path, monkeypatch):
    monkeypatch.setattr(retrieval, "_index_path", lambda: str(tmp_path / "rag.joblib"))
    assert retrieval.find_similar(db_session, "fusible grillé", top_k=2)
    fp_before = retrieval.get_index(db_session).fingerprint

    stop = datetime.now(timezone.utc) - timedelta(hours=3)
    db_session.add(
        Intervention(
            equipment_id=corpus.id, technician_id=technician.id,
            cw=stop.date().isocalendar().week, date=stop.date(), stop_time=stop,
            start_time=stop, end_time=stop + timedelta(minutes=10),
            status=InterventionStatus.finished, kind=InterventionKind.corrective,
            problem_description="roulement grippé bruit anormal", action_taken="graissage roulement",
            failure_type="Mechanical",
        )
    )
    db_session.commit()
    # The fingerprint changed → lazy rebuild → the new case is findable now.
    assert retrieval.get_index(db_session).fingerprint != fp_before
    hits = retrieval.find_similar(db_session, "roulement grippé", top_k=1)
    assert hits and "roulement" in hits[0]["problem"]


# --------------------------------------------------------------- clustering
def test_clustering_groups_failure_modes(db_session, corpus):
    out = cluster_failure_modes(db_session)
    assert out["cases_analyzed"] >= 9
    assert out["clusters"], "expected clusters"
    top = out["clusters"][0]
    assert top["cases"] >= 1 and top["label_terms"]
    assert "total_downtime_hours" in top


# -------------------------------------------------------------------- tools
def test_tools_execute_and_report_errors_as_data(db_session, corpus):
    kpis = execute_tool(db_session, "get_kpi_summary", {"group_by": "equipment"})
    assert "rows" in kpis and "error" not in kpis

    found = execute_tool(db_session, "find_equipment", {"name": "laser"})
    assert any(m["machine"] == "LASER 02" for m in found["matches"])

    profile = execute_tool(db_session, "get_machine_profile", {"equipment_id": corpus.id})
    assert profile["total_interventions"] >= 5
    assert profile["failure_types"][0]["count"] >= 1

    assert "error" in execute_tool(db_session, "no_such_tool", {})
    assert "error" in execute_tool(db_session, "get_machine_profile", {"equipment_id": 99999})


# -------------------------------------------------------------- agent loop
def test_agent_loop_calls_tool_then_answers(db_session, corpus, monkeypatch):
    calls = {"n": 0}

    def fake_chat(messages, tools=None, temperature=0.2, max_tokens=4096):
        calls["n"] += 1
        if calls["n"] == 1:  # first round: the model asks for a tool
            return {
                "content": None,
                "tool_calls": [{
                    "id": "call_1", "type": "function",
                    "function": {"name": "get_pareto", "arguments": json.dumps({"top": 3})},
                }],
            }
        # second round: it has the data and answers
        tool_msgs = [m for m in messages if m.get("role") == "tool"]
        assert tool_msgs, "tool result must be fed back to the model"
        return {"content": "MACH downtime explained.", "tool_calls": None}

    monkeypatch.setattr(llm_mod, "chat", fake_chat)
    result = agent_mod.run_agent(db_session, [{"role": "user", "content": "why so much downtime?"}])
    assert result["reply"] == "MACH downtime explained."
    assert len(result["trace"]) == 1
    assert result["trace"][0]["tool"] == "get_pareto" and result["trace"][0]["ok"]


def test_chat_endpoint_requires_configuration(client, admin_headers, monkeypatch):
    monkeypatch.setattr(llm_mod, "is_configured", lambda: False)
    res = client.post(
        "/api/assistant/chat",
        json={"messages": [{"role": "user", "content": "hello"}]},
        headers=admin_headers,
    )
    assert res.status_code == 503


# ------------------------------------------------------------ weekly report
def test_report_data_is_deterministic_and_llm_free(db_session, corpus, monkeypatch):
    # If anything in the data path touched the LLM, this would explode.
    def boom(*a, **k):
        raise AssertionError("build_report_data must never call the LLM")
    monkeypatch.setattr(llm_mod, "chat", boom)

    year, cw = report_mod.last_completed_week()
    data = report_mod.build_report_data(db_session, year, cw)
    assert data["period"]["cw"] == cw
    assert {c["id"] for c in data["charts"]} >= {"trend_availability", "pareto", "failure_types"}
    assert isinstance(data["overall"]["interventions"], int)


def test_report_generates_without_ai_and_upserts(db_session, corpus, monkeypatch):
    monkeypatch.setattr(llm_mod, "is_configured", lambda: False)
    r1 = report_mod.generate_report(db_session)
    assert r1.status == "no_ai"
    assert json.loads(r1.data)["charts"]  # data & charts exist regardless of AI

    # Regenerating the same week replaces, not duplicates.
    r2 = report_mod.generate_report(db_session)
    assert r2.id == r1.id


def test_report_narrative_parsed_when_llm_works(db_session, corpus, monkeypatch):
    narrative = {"executive_summary": "Week ok.", "highlights": ["x"], "concerns": [], "recommendations": ["y"]}
    monkeypatch.setattr(llm_mod, "is_configured", lambda: True)
    monkeypatch.setattr(llm_mod, "chat", lambda *a, **k: {"content": json.dumps(narrative)})
    r = report_mod.generate_report(db_session)
    assert r.status == "complete"
    assert json.loads(r.narrative)["executive_summary"] == "Week ok."
