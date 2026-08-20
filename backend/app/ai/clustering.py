# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""Failure-mode clustering over past maintenance reports.

Groups a scope's interventions (a machine, a line, a project, or everything)
into recurring failure modes with KMeans over word-level TF-IDF vectors, and
labels each cluster with its most characteristic terms plus downtime cost.
This is what lets the assistant answer "what usually goes wrong with X?" with
evidence instead of anecdotes.

Word-level vectors here (vs char n-grams in retrieval) because cluster LABELS
must be human-readable terms. Runs on demand — clustering is scope-dependent so
it cannot be precomputed once — but the corpus is capped at the 2000 most
recent cases, keeping it sub-second on CPU.
"""
from __future__ import annotations

from sklearn.cluster import KMeans
from sklearn.feature_extraction.text import TfidfVectorizer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from ..models import Equipment, Intervention, InterventionStatus, Line

# Minimal FR/EN stopword list for label quality (sklearn only ships English).
STOPWORDS = {
    "the", "and", "for", "with", "avec", "les", "des", "une", "dans", "pour",
    "sur", "est", "pas", "par", "aux", "ses", "son", "ces", "cette", "aussi",
    "very", "from", "that", "this", "was", "are", "has", "have", "been",
}


def _corpus(db: Session, equipment_id=None, line_id=None, project_id=None, limit: int = 2000):
    query = (
        select(Intervention)
        .options(
            joinedload(Intervention.equipment).joinedload(Equipment.line).joinedload(Line.project),
            # repair_time_seconds is read per member below — eager-load the
            # segments it walks, or this is one SELECT per intervention.
            selectinload(Intervention.segments),
        )
        .join(Intervention.equipment)
        .join(Equipment.line)
        .where(Intervention.status == InterventionStatus.finished)
        .order_by(Intervention.date.desc())
        .limit(limit)
    )
    if equipment_id is not None:
        query = query.where(Intervention.equipment_id == equipment_id)
    if line_id is not None:
        query = query.where(Equipment.line_id == line_id)
    if project_id is not None:
        query = query.where(Line.project_id == project_id)
    return list(db.scalars(query))


def cluster_failure_modes(
    db: Session,
    equipment_id: int | None = None,
    line_id: int | None = None,
    project_id: int | None = None,
    n_clusters: int | None = None,
) -> dict:
    """Cluster the scope's interventions into recurring failure modes.
    Returns clusters sorted by total downtime (the costliest mode first)."""
    rows = _corpus(db, equipment_id, line_id, project_id)
    if len(rows) < 6:
        return {"clusters": [], "cases_analyzed": len(rows), "note": "Not enough cases in this scope to cluster (need at least 6)."}

    texts = [
        " ".join(p for p in (iv.failure_type, iv.problem_description, iv.action_taken) if p) or "unspecified"
        for iv in rows
    ]
    vectorizer = TfidfVectorizer(
        analyzer="word", ngram_range=(1, 2), max_features=8000, min_df=1, stop_words=list(STOPWORDS)
    )
    matrix = vectorizer.fit_transform(texts)

    k = n_clusters or min(8, max(2, len(rows) // 15))
    k = min(k, len(rows) - 1)
    km = KMeans(n_clusters=k, n_init=5, random_state=42)
    labels = km.fit_predict(matrix)

    terms = vectorizer.get_feature_names_out()
    clusters = []
    for c in range(k):
        members = [rows[i] for i in range(len(rows)) if labels[i] == c]
        if not members:
            continue
        # Top terms of the centroid = the cluster's human-readable label.
        centroid = km.cluster_centers_[c]
        top_terms = [terms[i] for i in centroid.argsort()[::-1][:5] if centroid[i] > 0]

        downtime_h = sum((iv.downtime_seconds or 0) for iv in members) / 3600
        repairs = [iv.repair_time_seconds for iv in members if iv.repair_time_seconds]
        machine_counts: dict[str, int] = {}
        for iv in members:
            machine_counts[iv.equipment.name] = machine_counts.get(iv.equipment.name, 0) + 1
        top_machines = sorted(machine_counts.items(), key=lambda kv: kv[1], reverse=True)[:3]

        clusters.append(
            {
                "label_terms": top_terms,
                "cases": len(members),
                "total_downtime_hours": round(downtime_h, 1),
                "avg_repair_minutes": round(sum(repairs) / len(repairs) / 60, 1) if repairs else None,
                "top_machines": [{"machine": m, "cases": n} for m, n in top_machines],
                "example_problems": [
                    (iv.problem_description or iv.failure_type)[:160] for iv in members[:2]
                ],
                "example_intervention_ids": [iv.id for iv in members[:3]],
            }
        )
    clusters.sort(key=lambda cl: cl["total_downtime_hours"], reverse=True)
    return {"clusters": clusters, "cases_analyzed": len(rows), "note": ""}
