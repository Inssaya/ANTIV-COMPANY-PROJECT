# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Similar-case retrieval over past maintenance reports (the "R" in RAG).

Method: TF-IDF over character n-grams (3-5) of each finished intervention's
text (machine + failure type + problem + action). Character n-grams keep it
tolerant to the shop-floor reality of the corpus — French/English mixed,
typos ("nétoyage destributeur"), abbreviations — with zero external services:
scikit-learn only, fully on-CPU, works on-premise.

Caching (per the operating model: heavy things run at night, saved to a file):
the index is built by the nightly scheduler job and persisted with joblib to
the models volume, exactly like the Level-2 ML models. At query time it is
served from process memory; a fingerprint (row count + max id) detects new
interventions and triggers a lazy rebuild, so answers are never stale even
between nightly runs. Rebuilds are sub-second at this data volume (~15k/yr).
"""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..config import get_settings
from ..models import Equipment, Intervention, InterventionStatus, Line

logger = logging.getLogger("uvicorn.error")

# Bump INDEX_VERSION whenever _doc_text or the vectorizer changes: the
# fingerprint only tracks the DATA, so without it a stored index built by an
# older text/weighting scheme would keep being loaded and silently served.
INDEX_VERSION = 2
INDEX_FILENAME = f"rag_index_v{INDEX_VERSION}.joblib"


@dataclass
class RagIndex:
    fingerprint: tuple[int, int]  # (count, max_id) of finished interventions
    vectorizer: TfidfVectorizer
    matrix: object  # scipy sparse, docs × features
    ids: list[int]
    equipment_ids: list[int]
    line_ids: list[int]
    project_ids: list[int]


_cache: RagIndex | None = None
_lock = threading.Lock()


def _doc_text(iv: Intervention) -> str:
    """What the similarity is computed over.

    Deliberately EXCLUDES the machine and line name. Including them made every
    query rank by name overlap — asking about "fuite hydraulique" returned
    whatever machine had a similar-looking name instead of similar failures.
    Scope is a filter (equipment_id/line_id/project_id), not a similarity
    signal. The symptom text is repeated so it outweighs the category label."""
    problem = iv.problem_description or ""
    return " ".join(
        part
        for part in (
            iv.failure_type,
            problem,
            problem,  # the symptom is the query; weight it above the category
            iv.action_taken,
        )
        if part
    )


def _fingerprint(db: Session) -> tuple[int, int]:
    row = db.execute(
        select(func.count(), func.coalesce(func.max(Intervention.id), 0)).where(
            Intervention.status == InterventionStatus.finished
        )
    ).one()
    return int(row[0]), int(row[1])


def build_index(db: Session) -> RagIndex | None:
    """Vectorize every finished intervention. Returns None when the corpus is
    too small to be meaningful (fewer than 5 cases)."""
    rows = list(
        db.scalars(
            select(Intervention)
            .options(joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project))
            .where(Intervention.status == InterventionStatus.finished)
            .order_by(Intervention.id)
        )
    )
    if len(rows) < 5:
        return None
    texts = [_doc_text(iv) for iv in rows]
    vectorizer = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=60000, min_df=1)
    matrix = vectorizer.fit_transform(texts)
    return RagIndex(
        fingerprint=_fingerprint(db),
        vectorizer=vectorizer,
        matrix=matrix,
        ids=[iv.id for iv in rows],
        equipment_ids=[iv.equipment_id for iv in rows],
        line_ids=[iv.equipment.line_id for iv in rows],
        project_ids=[iv.equipment.line.project_id for iv in rows],
    )


def _index_path() -> str:
    return os.path.join(get_settings().models_dir, INDEX_FILENAME)


def build_and_save(db: Session) -> RagIndex | None:
    """Nightly entry point: rebuild the index and persist it to the models volume."""
    global _cache
    index = build_index(db)
    if index is not None:
        try:
            os.makedirs(get_settings().models_dir, exist_ok=True)
            joblib.dump(index, _index_path())
        except OSError:
            logger.exception("Could not persist the RAG index (kept in memory only)")
    with _lock:
        _cache = index
    return index


def get_index(db: Session) -> RagIndex | None:
    """Fresh index, cheapest source first: memory → disk file → rebuild."""
    global _cache
    fp = _fingerprint(db)
    with _lock:
        if _cache is not None and _cache.fingerprint == fp:
            return _cache
    # Try the file the nightly job wrote.
    try:
        if os.path.isfile(_index_path()):
            loaded: RagIndex = joblib.load(_index_path())
            if loaded.fingerprint == fp:
                with _lock:
                    _cache = loaded
                return loaded
    except Exception:  # corrupt/incompatible file → just rebuild
        logger.warning("Stored RAG index unreadable; rebuilding")
    return build_and_save(db)


def find_similar(
    db: Session,
    query: str,
    top_k: int = 5,
    equipment_id: int | None = None,
    line_id: int | None = None,
    project_id: int | None = None,
) -> list[dict]:
    """The retrieval tool: past cases most similar to `query`, optionally
    restricted to a machine / line / project. Display fields are re-read from
    the DB so corrected interventions always show their current text."""
    index = get_index(db)
    if index is None or not query.strip():
        return []

    q_vec = index.vectorizer.transform([query])
    sims = (index.matrix @ q_vec.T).toarray().ravel()  # cosine: TF-IDF rows are L2-normalized

    candidates = []
    for pos, iv_id in enumerate(index.ids):
        if equipment_id is not None and index.equipment_ids[pos] != equipment_id:
            continue
        if line_id is not None and index.line_ids[pos] != line_id:
            continue
        if project_id is not None and index.project_ids[pos] != project_id:
            continue
        if sims[pos] > 0.02:  # drop pure noise
            candidates.append((float(sims[pos]), iv_id, pos))
    candidates.sort(reverse=True)

    # Collapse near-duplicates (MMR-lite). Shop-floor history repeats itself: the
    # same fault is logged in near-identical words dozens of times, so a plain
    # top-k is often five copies of one story — tokens spent to tell the model
    # nothing new. Rather than drop the repeats, COUNT them: "this same case
    # recurred 47 times" is exactly the signal a supervisor acts on. Each slot
    # therefore carries one representative case plus how often it recurred.
    wanted = max(1, min(top_k, 20))
    top: list[tuple[float, int, int]] = []
    recurrences: dict[int, int] = {}
    for cand in candidates:
        twin = next(
            (
                chosen
                for chosen in top
                if float((index.matrix[cand[2]] @ index.matrix[chosen[2]].T).toarray().ravel()[0]) > 0.92
            ),
            None,
        )
        if twin is not None:
            recurrences[twin[1]] = recurrences.get(twin[1], 1) + 1
            continue
        if len(top) >= wanted:
            continue  # keep scanning: later candidates may still be twins of a kept one
        top.append(cand)
        recurrences[cand[1]] = 1
    if not top:
        return []

    by_id = {
        iv.id: iv
        for iv in db.scalars(
            select(Intervention)
            .options(
                joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
                # repair_minutes below reads repair_time_seconds → walks `segments`.
                selectinload(Intervention.segments),
            )
            .where(Intervention.id.in_([iv_id for _, iv_id, _ in top]))
        )
    }
    results = []
    for sim, iv_id, _pos in top:
        iv = by_id.get(iv_id)
        if iv is None:
            continue
        recurred = recurrences.get(iv_id, 1)
        results.append(
            {
                "intervention_id": iv.id,
                "similarity": round(sim, 3),
                # How many near-identical cases this one represents (1 = unique).
                # A high count IS the finding: a chronic, repeating fault.
                "similar_occurrences": recurred,
                "date": iv.date.isoformat(),
                "machine": iv.equipment.name,
                "line": iv.equipment.line.name,
                "project": iv.equipment.line.project.name,
                "failure_type": iv.failure_type,
                "kind": getattr(iv.kind, "value", str(iv.kind)),
                "problem": (iv.problem_description or "")[:300],
                "action_taken": (iv.action_taken or "")[:300],
                "downtime_minutes": round(iv.downtime_seconds / 60, 1) if iv.downtime_seconds else None,
                "repair_minutes": round(iv.repair_time_seconds / 60, 1) if iv.repair_time_seconds else None,
                "parts_used": [f"{p.part_name} ×{float(p.quantity):g}" for p in iv.parts],
            }
        )
    return results
