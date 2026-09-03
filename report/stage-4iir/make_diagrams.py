# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
"""Generates every UML-style figure used by the French PFA report, as PNGs.

Plain matplotlib (rectangles + arrows), not a UML tool — no PlantUML/Graphviz
available in this environment. Kept intentionally simple and legible rather
than decorative; every diagram matches the actual schema/routes in
backend/app/models.py and backend/app/routers/.
"""
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Ellipse, Rectangle
from matplotlib.lines import Line2D
import os

OUT = os.path.join(os.path.dirname(__file__), "figures")
os.makedirs(OUT, exist_ok=True)

NAVY = "#1b2733"
INK = "#1b2733"
LINE = "#6b7683"
ACCENT = "#c00000"  # matches the template's chapter-banner red
FILL = "#f4f5f7"
WHITE = "#ffffff"


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


# --------------------------------------------------------------------- 1. Use case diagram
def use_case_diagram():
    fig, ax = plt.subplots(figsize=(10, 8))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 12)
    ax.axis("off")

    # System boundary
    ax.add_patch(Rectangle((2.3, 0.8), 5.6, 10.4, fill=False, edgecolor=INK, linewidth=1.4))
    ax.text(5.1, 11.35, "Plateforme de suivi des interventions et prédiction des pannes",
            ha="center", va="center", fontsize=9.5, fontweight="bold")

    def actor(x, y, label):
        # stick figure
        ax.add_patch(Ellipse((x, y + 0.95), 0.32, 0.32, fill=False, edgecolor=INK, linewidth=1.3))
        ax.plot([x, x], [y + 0.79, y + 0.15], color=INK, linewidth=1.3)
        ax.plot([x - 0.32, x + 0.32], [y + 0.6, y + 0.6], color=INK, linewidth=1.3)
        ax.plot([x, x - 0.28], [y + 0.15, y - 0.15], color=INK, linewidth=1.3)
        ax.plot([x, x + 0.28], [y + 0.15, y - 0.15], color=INK, linewidth=1.3)
        ax.text(x, y - 0.35, label, ha="center", va="top", fontsize=9.5, fontweight="bold")

    def usecase(x, y, label, w=2.6, h=0.62, fs=7.6):
        e = Ellipse((x, y), w, h, facecolor=FILL, edgecolor=INK, linewidth=1.1)
        ax.add_patch(e)
        ax.text(x, y, label, ha="center", va="center", fontsize=fs, wrap=True)
        return (x, y)

    def link(p1, p2, dx1=0.0, dy1=0.0):
        ax.plot([p1[0] + dx1, p2[0]], [p1[1] + dy1, p2[1]], color=LINE, linewidth=0.9, zorder=0)

    tech = (0.9, 6.0)
    admin = (9.1, 6.0)
    actor(*tech, "Technicien")
    actor(*admin, "Administrateur")

    uc_common_y = [10.2, 9.15]
    uc_common = [
        usecase(5.1, 10.2, "S'authentifier"),
        usecase(5.1, 9.15, "Consulter le tableau\nde bord"),
    ]
    uc_tech = [
        usecase(4.2, 7.9, "Démarrer une\nintervention"),
        usecase(4.2, 6.8, "Clôturer une\nintervention"),
        usecase(4.2, 5.7, "Céder / reprendre\nune intervention"),
        usecase(4.2, 4.6, "Consulter l'historique\ndes interventions"),
    ]
    uc_admin = [
        usecase(6.4, 7.9, "Gérer le catalogue\n(projets, lignes, équipements)"),
        usecase(6.4, 6.9, "Gérer les comptes\nutilisateurs"),
        usecase(6.4, 5.9, "Importer / exporter\nles données"),
        usecase(6.4, 4.9, "Gérer les sauvegardes\nde la base"),
        usecase(6.4, 3.9, "Consulter les prédictions\nde pannes"),
        usecase(6.4, 2.9, "Interroger l'assistant IA"),
        usecase(6.4, 1.9, "Définir les objectifs\nKPI"),
    ]

    for uc in uc_common:
        link(tech, uc, dy1=0.0)
        link(admin, uc, dy1=0.0)
    for uc in uc_tech:
        link(tech, uc)
    for uc in uc_admin:
        link(admin, uc)

    # <<include>> relation example
    ax.annotate("", xy=(4.2, 7.62), xytext=(4.2, 8.18),
                arrowprops=dict(arrowstyle="->", linestyle="dashed", color=LINE, linewidth=0.9))

    save(fig, "01-cas-utilisation.png")


# --------------------------------------------------------------------- 2. Sequence diagram: Authentification
def sequence_auth():
    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    actors = [
        (1.0, "Utilisateur"),
        (3.6, "Interface React\n(LoginPage)"),
        (6.3, "API FastAPI\n/api/auth/login"),
        (8.9, "Base de données\nPostgreSQL"),
    ]
    top = 5.7
    bottom = 0.5
    for x, label in actors:
        ax.add_patch(FancyBboxPatch((x - 0.85, top - 0.25), 1.7, 0.5,
                                     boxstyle="round,pad=0.02", facecolor=FILL, edgecolor=INK, linewidth=1.1))
        ax.text(x, top, label, ha="center", va="center", fontsize=8, fontweight="bold")
        ax.plot([x, x], [top - 0.25, bottom], color=LINE, linewidth=1.0, linestyle=(0, (4, 3)))

    def msg(x1, x2, y, label, dashed=False, fs=7.6):
        style = "->" if not dashed else "->"
        ls = "dashed" if dashed else "solid"
        ax.annotate("", xy=(x2, y), xytext=(x1, y),
                    arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.1, linestyle=ls))
        mid = (x1 + x2) / 2
        ax.text(mid, y + 0.12, label, ha="center", va="bottom", fontsize=fs)

    ux, ix, ax_, dx = 1.0, 3.6, 6.3, 8.9
    msg(ux, ix, 5.0, "saisit email + mot de passe")
    msg(ix, ax_, 4.55, "POST /api/auth/login")
    msg(ax_, dx, 4.1, "SELECT user WHERE email = ?")
    msg(dx, ax_, 3.7, "ligne utilisateur (hash bcrypt)", dashed=True)
    ax.text(ax_, 3.35, "vérifie le mot de passe (bcrypt)\ngénère un jeton JWT", ha="center", fontsize=7.2,
            style="italic")
    msg(ax_, ix, 2.75, "200 OK { access_token }", dashed=True)
    ax.text(ix, 2.4, "stocke le jeton\n(localStorage)", ha="center", fontsize=7.2, style="italic")
    msg(ix, ux, 2.0, "redirige vers le tableau de bord", dashed=True)

    # alt frame: bad credentials
    ax.add_patch(Rectangle((0.55, 0.55), 8.9, 1.05, fill=False, edgecolor=LINE, linewidth=1.0))
    ax.text(0.68, 1.5, "alt", fontsize=7.2, fontweight="bold")
    ax.text(1.15, 1.5, "[identifiants invalides]", fontsize=7.0, style="italic")
    msg(ax_, ix, 1.15, "401 Unauthorized", dashed=True, fs=7.0)
    msg(ix, ux, 0.8, "affiche « email ou mot de passe incorrect »", fs=6.8)

    save(fig, "02-sequence-authentification.png")


# --------------------------------------------------------------------- 3. Sequence diagram: Démarrer une intervention
def sequence_start_intervention():
    fig, ax = plt.subplots(figsize=(9.5, 5.6))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6.4)
    ax.axis("off")

    actors = [
        (1.0, "Technicien"),
        (3.6, "Interface React\n(Intervention.tsx)"),
        (6.3, "API FastAPI\n/api/interventions"),
        (8.9, "Base de données\nPostgreSQL"),
    ]
    top = 5.9
    bottom = 0.3
    for x, label in actors:
        ax.add_patch(FancyBboxPatch((x - 0.85, top - 0.25), 1.7, 0.5,
                                     boxstyle="round,pad=0.02", facecolor=FILL, edgecolor=INK, linewidth=1.1))
        ax.text(x, top, label, ha="center", va="center", fontsize=8, fontweight="bold")
        ax.plot([x, x], [top - 0.25, bottom], color=LINE, linewidth=1.0, linestyle=(0, (4, 3)))

    def msg(x1, x2, y, label, dashed=False, fs=7.3):
        ax.annotate("", xy=(x2, y), xytext=(x1, y),
                    arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.1,
                                     linestyle="dashed" if dashed else "solid"))
        ax.text((x1 + x2) / 2, y + 0.12, label, ha="center", va="bottom", fontsize=fs)

    ux, ix, ax_, dx = 1.0, 3.6, 6.3, 8.9
    msg(ux, ix, 5.05, "sélectionne l'équipement en panne,\nsaisit le type et la description")
    msg(ix, ax_, 4.35, "POST /interventions/start")
    msg(ax_, dx, 3.9, "vérifie qu'aucune intervention\nn'est déjà ouverte sur la machine")
    msg(dx, ax_, 3.25, "aucune intervention active", dashed=True)
    msg(ax_, dx, 2.75, "INSERT Intervention\n(status = in_progress)")
    msg(ax_, dx, 2.1, "INSERT InterventionSegment\n(started_at = maintenant)")
    msg(dx, ax_, 1.6, "identifiants générés", dashed=True)
    msg(ax_, ix, 1.15, "201 Created { intervention }", dashed=True)
    ax.text(ix, 0.85, "démarre le chronomètre de réparation", ha="center", fontsize=7.0, style="italic")
    msg(ix, ux, 0.45, "affiche la fiche d'intervention en cours", dashed=True, fs=6.8)

    save(fig, "03-sequence-demarrer-intervention.png")


# --------------------------------------------------------------------- 4. Class diagram
def class_diagram():
    fig, ax = plt.subplots(figsize=(15, 10.5))
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 11.5)
    ax.axis("off")

    ROW_H = 0.30
    TITLE_H = 0.46
    PAD = 0.22

    def uml_class(x, top_y, w, title, attrs, methods=None):
        """top_y = y coordinate of the TOP of the box; height is computed from content."""
        n_sep = 1 if methods else 0
        h = TITLE_H + PAD + len(attrs) * ROW_H + (0.14 * n_sep) + (len(methods or []) * ROW_H) + PAD * 0.4
        y = top_y - h
        ax.add_patch(Rectangle((x, y), w, h, facecolor=WHITE, edgecolor=INK, linewidth=1.2, zorder=2))
        ax.add_patch(Rectangle((x, y + h - TITLE_H), w, TITLE_H, facecolor=FILL, edgecolor=INK, linewidth=1.2, zorder=2))
        ax.text(x + w / 2, y + h - TITLE_H / 2, title, ha="center", va="center", fontsize=9, fontweight="bold", zorder=3)
        cy = y + h - TITLE_H - PAD / 2
        for a in attrs:
            ax.text(x + 0.15, cy, a, ha="left", va="top", fontsize=7.3, family="monospace", zorder=3)
            cy -= ROW_H
        if methods:
            ax.plot([x + 0.06, x + w - 0.06], [cy + ROW_H * 0.35, cy + ROW_H * 0.35], color=INK, linewidth=0.8, zorder=3)
            cy -= 0.14
            for m in methods:
                ax.text(x + 0.15, cy, m, ha="left", va="top", fontsize=7.3, family="monospace", style="italic", zorder=3)
                cy -= ROW_H
        return (x, y, w, h)

    def anchor(c, side):
        x, y, w, h = c
        return {"right": (x + w, y + h / 2), "left": (x, y + h / 2),
                "top": (x + w / 2, y + h), "bottom": (x + w / 2, y)}[side]

    def rel(c1, c2, p1, p2, label="", mult1="", mult2="", label_dx=0.0, label_dy=0.12):
        pt1, pt2 = anchor(c1, p1), anchor(c2, p2)
        ax.plot([pt1[0], pt2[0]], [pt1[1], pt2[1]], color=LINE, linewidth=1.0, zorder=1)
        mx, my = (pt1[0] + pt2[0]) / 2 + label_dx, (pt1[1] + pt2[1]) / 2
        if label:
            ax.text(mx, my + label_dy, label, ha="center", fontsize=7.0, style="italic", zorder=3,
                     bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none"))
        if mult1:
            ax.text(pt1[0] + (0.18 if p1 == "right" else -0.18 if p1 == "left" else 0),
                     pt1[1] + (0.16 if p1 in ("top",) else -0.16 if p1 == "bottom" else 0.16),
                     mult1, fontsize=6.6, ha="center", zorder=3)
        if mult2:
            ax.text(pt2[0] + (0.18 if p2 == "right" else -0.18 if p2 == "left" else 0),
                     pt2[1] + (0.16 if p2 in ("top",) else -0.16 if p2 == "bottom" else 0.16),
                     mult2, fontsize=6.6, ha="center", zorder=3)

    TOP = 11.3
    # Row 1 (catalogue): Project -> Line -> Equipment
    project = uml_class(0.3, TOP, 2.4, "Project", ["- id : int", "- name : string"])
    line = uml_class(3.3, TOP, 2.5, "Line", ["- id : int", "- name : string", "- project_id : FK"])
    equipment = uml_class(6.4, TOP, 2.7, "Equipment",
                           ["- id : int", "- name : string", "- line_id : FK", "- n_shift : int",
                            "- h_shift : numeric", "- is_active : bool", "- serial_no : string"])

    # Row 2 (people): User, FailureType — far left, well clear of the Intervention cluster
    user = uml_class(0.3, 7.9, 2.7, "User",
                      ["- id : int", "- full_name : string", "- matricule : string",
                       "- email : string", "- role : {technician, admin}", "- is_active : bool"])
    failure = uml_class(0.3, 4.6, 2.7, "FailureType", ["- id : int", "- name : string", "- is_active : bool"])

    # Row 2-3 (core): Intervention, its parts/segments
    intervention = uml_class(10.2, 11.3, 3.3, "Intervention",
                              ["- id : int", "- equipment_id : FK", "- technician_id : FK",
                               "- active_technician_id : FK", "- date : date", "- stop_time : datetime",
                               "- start_time : datetime", "- end_time : datetime",
                               "- status : {in_progress, finished}",
                               "- kind : {corrective, preventive}", "- failure_type : string"],
                              ["+ downtime_seconds()", "+ repair_time_seconds()"])
    segment = uml_class(10.2, 5.15, 3.3, "InterventionSegment",
                         ["- id : int", "- intervention_id : FK", "- technician_id : FK",
                          "- started_at : datetime", "- ended_at : datetime"])
    part = uml_class(6.4, 5.15, 3.3, "InterventionPart",
                      ["- id : int", "- intervention_id : FK", "- part_name : string", "- quantity : numeric"])

    # Row 4 (predictive): Prediction, ModelVersion
    prediction = uml_class(10.2, 2.55, 3.3, "Prediction",
                            ["- id : int", "- equipment_id : FK", "- run_date : datetime",
                             "- score : numeric", "- risk_level : {red, orange, green}",
                             "- model_version : string"])
    model_v = uml_class(6.4, 1.65, 3.3, "ModelVersion",
                         ["- id : int", "- name : string", "- level : int", "- is_champion : bool"])

    rel(project, line, "right", "left", mult1="1", mult2="*")
    rel(line, equipment, "right", "left", mult1="1", mult2="*")
    rel(equipment, intervention, "top", "left", "concerne", mult1="1", mult2="*", label_dy=0.18)
    rel(user, intervention, "right", "bottom", "ouvre", mult1="1", mult2="*", label_dy=0.18)
    rel(intervention, segment, "bottom", "top", "se compose de", mult1="1", mult2="*")
    rel(intervention, part, "bottom", "top", "consomme", mult1="1", mult2="*", label_dx=-1.9)
    rel(equipment, prediction, "bottom", "top", "reçoit", mult1="1", mult2="*", label_dx=1.6)
    rel(prediction, model_v, "left", "right", "produit par", mult1="*", mult2="1")

    save(fig, "04-diagramme-classes.png")


# --------------------------------------------------------------------- 5. Deployment diagram
def deployment_diagram():
    fig, ax = plt.subplots(figsize=(10, 7.4))
    ax.set_xlim(0, 10.6)
    ax.set_ylim(0, 8.6)
    ax.axis("off")

    def node(x, y, w, h, title, lines, fill=FILL, title_fs=9.2):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02",
                                     facecolor=fill, edgecolor=INK, linewidth=1.2, zorder=2))
        ax.text(x + w / 2, y + h - 0.30, title, ha="center", va="top", fontsize=title_fs,
                fontweight="bold", zorder=3)
        ty = y + h - 0.30 - 0.30 * title.count("\n") - 0.42
        for l in lines:
            ax.text(x + w / 2, ty, l, ha="center", va="top", fontsize=7.3, zorder=3)
            ty -= 0.28
        return (x, y, w, h)

    client = node(0.35, 5.4, 2.4, 2.0, "«nœud»\nPoste client", ["Navigateur web", "(React SPA)"])

    # Server boundary drawn as a plain rectangle with its OWN single label —
    # no other node() call may overlap this title band (y > 7.6).
    sx, sy, sw, sh = 3.35, 0.35, 6.9, 7.75
    ax.add_patch(Rectangle((sx, sy), sw, sh, fill=False, edgecolor=INK, linewidth=1.3, zorder=1))
    ax.text(sx + sw / 2, sy + sh - 0.28, "«nœud»  Serveur (Docker Compose)",
            ha="center", va="top", fontsize=9.4, fontweight="bold", zorder=3)

    app = node(3.75, 5.15, 2.7, 1.95, "«conteneur»\napp",
               ["FastAPI (API REST)", "React (statique)", "Ordonnanceur prédictif"])
    db = node(6.95, 5.15, 2.9, 1.95, "«conteneur»\ndb", ["PostgreSQL 16"])
    backup = node(3.75, 2.95, 2.7, 1.75, "«conteneur»\nbackup", ["pg_dump quotidien", "→ ./backups"])
    models_vol = node(6.95, 2.95, 2.9, 1.75, "«volume»\n./models", ["Modèles de prédiction", "(fichiers joblib)"])
    llm = node(3.75, 0.75, 6.1, 1.7, "«service externe»",
               ["Fournisseur LLM (assistant IA)", "appelé en HTTPS depuis app"], title_fs=8.4)

    def link(c1, c2, label="", p1="right", p2="left", label_pos=0.5, label_dy=0.14, label_dx=0.0):
        x1, y1, w1, h1 = c1
        x2, y2, w2, h2 = c2
        pt1 = {"right": (x1 + w1, y1 + h1 / 2), "left": (x1, y1 + h1 / 2),
               "top": (x1 + w1 / 2, y1 + h1), "bottom": (x1 + w1 / 2, y1)}[p1]
        pt2 = {"right": (x2 + w2, y2 + h2 / 2), "left": (x2, y2 + h2 / 2),
               "top": (x2 + w2 / 2, y2 + h2), "bottom": (x2 + w2 / 2, y2)}[p2]
        ax.annotate("", xy=pt2, xytext=pt1, arrowprops=dict(arrowstyle="-", color=LINE, linewidth=1.1), zorder=1)
        lx = pt1[0] + (pt2[0] - pt1[0]) * label_pos + label_dx
        ly = pt1[1] + (pt2[1] - pt1[1]) * label_pos + label_dy
        if label:
            ax.text(lx, ly, label, ha="center", fontsize=6.9, zorder=3,
                    bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none"))

    link(client, app, "HTTPS / JSON", p1="right", p2="left")
    link(app, db, "SQL (SQLAlchemy)", p1="right", p2="left")
    link(app, backup, "", p1="bottom", p2="top")
    link(backup, db, "pg_dump", p1="right", p2="bottom", label_pos=0.7, label_dy=-0.18)
    link(app, models_vol, "lecture /\nécriture", p1="right", p2="top", label_pos=0.75, label_dx=0.35)
    link(app, llm, "", p1="bottom", p2="top")

    save(fig, "05-diagramme-deploiement.png")


# --------------------------------------------------------------------- 6. Use case: Technicien
def use_case_technician():
    fig, ax = plt.subplots(figsize=(11, 9.5))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 11.5)
    ax.axis("off")

    ax.add_patch(Rectangle((2.6, 0.4), 8.1, 10.6, fill=False, edgecolor=INK, linewidth=1.4))
    ax.text(6.65, 10.75, "Plateforme — périmètre Technicien", ha="center", fontsize=10, fontweight="bold")

    def actor(x, y, label):
        ax.add_patch(Ellipse((x, y + 0.95), 0.34, 0.34, fill=False, edgecolor=INK, linewidth=1.3))
        ax.plot([x, x], [y + 0.78, y + 0.12], color=INK, linewidth=1.3)
        ax.plot([x - 0.34, x + 0.34], [y + 0.58, y + 0.58], color=INK, linewidth=1.3)
        ax.plot([x, x - 0.30], [y + 0.12, y - 0.20], color=INK, linewidth=1.3)
        ax.plot([x, x + 0.30], [y + 0.12, y - 0.20], color=INK, linewidth=1.3)
        ax.text(x, y - 0.42, label, ha="center", va="top", fontsize=9.5, fontweight="bold")

    def usecase(x, y, label, w=2.75, h=0.72, fill=FILL, fs=7.6):
        e = Ellipse((x, y), w, h, facecolor=fill, edgecolor=INK, linewidth=1.1, zorder=2)
        ax.add_patch(e)
        ax.text(x, y, label, ha="center", va="center", fontsize=fs, zorder=3)
        return (x, y, w, h)

    def rel(p1, uc, dx1=0.0, dy1=0.0):
        x2, y2, w2, h2 = uc
        ax.plot([p1[0] + dx1, x2 - w2 / 2], [p1[1] + dy1, y2], color=LINE, linewidth=0.9, zorder=1)

    def dep(uc1, uc2, label, style="dashed"):
        x1, y1, w1, h1 = uc1
        x2, y2, w2, h2 = uc2
        ax.annotate("", xy=(x2 + w2 / 2, y2), xytext=(x1 - w1 / 2, y1),
                    arrowprops=dict(arrowstyle="->", linestyle=style, color=LINE, linewidth=0.9), zorder=1)
        ax.text((x1 - w1 / 2 + x2 + w2 / 2) / 2, (y1 + y2) / 2 + 0.14, label,
                ha="center", fontsize=6.4, style="italic", zorder=3,
                bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none"))

    tech = (0.9, 5.4)
    actor(*tech, "Technicien")

    auth = usecase(4.6, 10.4, "S'authentifier")
    start = usecase(4.5, 9.15, "Démarrer une\nintervention (chronomètre)", fill="#eceef0")
    select_m = usecase(8.3, 9.15, "Sélectionner la machine\n(ligne → équipement)")
    handover = usecase(4.5, 7.95, "Céder l'intervention", fill="#eceef0")
    resume = usecase(4.5, 6.85, "Reprendre une\nintervention", fill="#eceef0")
    close = usecase(4.5, 5.55, "Clôturer\nl'intervention", fill="#eceef0")
    parts = usecase(8.3, 6.25, "Journaliser les\npièces consommées")
    durations = usecase(8.3, 5.15, "Calculer les durées\n(arrêt / réparation / pause)")
    manual = usecase(4.5, 4.15, "Saisir une intervention\nterminée (manuelle)")
    history = usecase(4.5, 2.95, "Consulter son\nhistorique")
    correct = usecase(8.3, 3.55, "Corriger une\nintervention")
    audit = usecase(8.3, 2.35, "Journaliser la\nmodification (audit)")
    profile = usecase(4.5, 1.55, "Gérer son profil")

    for uc in (auth, start, handover, resume, close, manual, history, profile):
        rel(tech, uc)

    dep(start, select_m, "«include»")
    dep(close, parts, "«include»")
    dep(close, durations, "«include»")
    dep(history, correct, "«extend»")
    dep(correct, audit, "«include»")

    save(fig, "06-usecase-technicien.png")


# --------------------------------------------------------------------- 7. Use case: Administrateur
def use_case_admin():
    fig, ax = plt.subplots(figsize=(11.5, 10.5))
    ax.set_xlim(0, 11.5)
    ax.set_ylim(0, 13)
    ax.axis("off")

    ax.add_patch(Rectangle((2.7, 0.6), 8.3, 11.9, fill=False, edgecolor=INK, linewidth=1.4))
    ax.text(6.85, 12.25, "Plateforme — périmètre Administrateur", ha="center", fontsize=10, fontweight="bold")
    ax.plot([2.7, 11.0], [1.55, 1.55], color=INK, linewidth=1.0)

    def actor(x, y, label, fs=9.5):
        ax.add_patch(Ellipse((x, y + 0.95), 0.34, 0.34, fill=False, edgecolor=INK, linewidth=1.3))
        ax.plot([x, x], [y + 0.78, y + 0.12], color=INK, linewidth=1.3)
        ax.plot([x - 0.34, x + 0.34], [y + 0.58, y + 0.58], color=INK, linewidth=1.3)
        ax.plot([x, x - 0.30], [y + 0.12, y - 0.20], color=INK, linewidth=1.3)
        ax.plot([x, x + 0.30], [y + 0.12, y - 0.20], color=INK, linewidth=1.3)
        ax.text(x, y - 0.42, label, ha="center", va="top", fontsize=fs, fontweight="bold")
        return (x, y + 0.58)

    def usecase(x, y, label, w=3.1, h=0.72, fill=FILL, fs=7.4):
        e = Ellipse((x, y), w, h, facecolor=fill, edgecolor=INK, linewidth=1.1, zorder=2)
        ax.add_patch(e)
        ax.text(x, y, label, ha="center", va="center", fontsize=fs, zorder=3)
        return (x, y, w, h)

    admin = actor(0.9, 8.6, "Administrateur")
    tech = actor(0.9, 1.0, "Technicien", fs=8.5)
    ax.annotate("", xy=(0.9, 1.95), xytext=(0.9, 7.15),
                arrowprops=dict(arrowstyle="-|>", color=LINE, linewidth=1.0))
    ax.text(1.15, 4.4, "généralisation", fontsize=6.8, rotation=90, color=LINE, style="italic")

    inherit = usecase(4.6, 11.5, "(tous les cas\ndu Technicien)", fill="white")
    catalog = usecase(4.5, 10.2, "Gérer le catalogue\n(projets / lignes / machines)")
    failtypes = usecase(8.6, 10.2, "Gérer les types\nde panne")
    users = usecase(4.5, 9.0, "Gérer les utilisateurs\net les rôles")
    kpi_targets = usecase(8.6, 9.0, "Définir les objectifs\nde KPI")
    dashboards = usecase(4.5, 7.8, "Consulter les tableaux\nde bord (KPI, Pareto)", fill="#eceef0")
    risks = usecase(8.6, 7.8, "Consulter les prédictions\nde pannes", fill="#eceef0")
    assistant = usecase(4.5, 6.6, "Interroger l'assistant\nconversationnel (IA)", fill="#eceef0")
    importexp = usecase(8.6, 6.6, "Importer l'historique /\nexporter")
    audit = usecase(4.5, 5.4, "Consulter la piste\nd'audit")
    backups = usecase(8.6, 5.4, "Gérer les\nsauvegardes", fill="#eceef0")

    system = (10.6, 1.05)
    ax.add_patch(Rectangle((system[0] - 0.55, system[1] - 0.3), 1.1, 0.65, fill=False, edgecolor=INK, linewidth=1.1))
    ax.text(system[0], system[1], "{auto}", ha="center", va="center", fontsize=7)
    ax.text(system[0], system[1] - 0.55, "Système", ha="center", fontsize=8.5, fontweight="bold")
    refresh = usecase(6.85, 1.05, "Rafraîchir la vue\nhebdomadaire des KPI", w=3.4, fill="#eceef0", fs=7.2)
    ax.annotate("", xy=(system[0] - 0.55, system[1]), xytext=(refresh[0] + refresh[2] / 2, refresh[1]),
                arrowprops=dict(arrowstyle="-", color=LINE, linewidth=0.9))

    for uc in (inherit, catalog, users, dashboards, assistant, audit):
        ax.plot([admin[0], uc[0] - uc[2] / 2], [admin[1], uc[1]], color=LINE, linewidth=0.9, zorder=1)
    for uc in (failtypes, kpi_targets, risks, importexp, backups):
        ax.plot([admin[0], uc[0] - uc[2] / 2], [admin[1], uc[1]], color=LINE, linewidth=0.9, zorder=1)

    save(fig, "07-usecase-administrateur.png")


# --------------------------------------------------------------------- 8. Architecture logicielle (layers)
def architecture_software():
    fig, ax = plt.subplots(figsize=(8.5, 8.5))
    ax.set_xlim(0, 8.5)
    ax.set_ylim(0, 10.5)
    ax.axis("off")

    def layer(y, title, subtitle, w=6.2, h=1.05, x=1.15, fill=FILL):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02",
                                     facecolor=fill, edgecolor=INK, linewidth=1.2, zorder=2))
        ax.text(x + w / 2, y + h * 0.62, title, ha="center", fontsize=10, fontweight="bold", zorder=3)
        ax.text(x + w / 2, y + h * 0.24, subtitle, ha="center", fontsize=8, style="italic", zorder=3)
        return (x, y, w, h)

    def arrow(y1, y2, label):
        ax.annotate("", xy=(4.25, y2), xytext=(4.25, y1),
                    arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.1))
        ax.text(4.65, (y1 + y2) / 2, label, fontsize=7.4, va="center", color=LINE)

    layer(8.9, "Navigateur — poste atelier", "React (SPA servie en statique)")
    arrow(8.9, 7.85, "HTTP /api")
    api = layer(6.85, "API REST — FastAPI", "routeurs, sécurité JWT")
    arrow(6.85, 5.8, "")
    metier = layer(4.8, "Couche métier", "KPI, règles de gestion, moteur prédictif, assistant IA")
    arrow(4.8, 3.75, "")
    orm = layer(2.75, "ORM SQLAlchemy", "+ migrations Alembic")
    arrow(2.75, 1.7, "")
    db = layer(0.7, "PostgreSQL 16", "données + vue matérialisée KPI", fill="#eceef0")

    ax.add_patch(FancyBboxPatch((0.2, -0.55), 3.0, 1.0, boxstyle="round,pad=0.02",
                                 facecolor="white", edgecolor=LINE, linewidth=1.0, linestyle="dashed", zorder=2))
    ax.text(1.7, -0.05, "volumes\n./backups · ./models", ha="center", fontsize=7.6, zorder=3)
    ax.annotate("", xy=(1.7, 0.42), xytext=(1.7, 0.7),
                arrowprops=dict(arrowstyle="-", color=LINE, linewidth=0.9))

    save(fig, "08-architecture-logicielle.png")


# --------------------------------------------------------------------- 9. Sequence: Enregistrer une intervention (boîte blanche, générique)
def sequence_record_boite_blanche():
    fig, ax = plt.subplots(figsize=(6.2, 9.2))
    ax.set_xlim(0, 6.2)
    ax.set_ylim(0, 12.6)
    ax.axis("off")

    actors = [(1.4, ":Technicien"), (4.6, ":Système")]
    top = 12.2
    bottom = 0.3
    for x, label in actors:
        ax.add_patch(Rectangle((x - 0.85, top - 0.4), 1.7, 0.5, facecolor="white", edgecolor=INK, linewidth=1.2, zorder=2))
        ax.text(x, top - 0.15, label, ha="center", va="center", fontsize=9, zorder=3)
        ax.plot([x, x], [top - 0.4, bottom], color=INK, linewidth=0.9, linestyle=(0, (2, 2)), zorder=1)

    ax.add_patch(Rectangle((1.32, 0.3), 0.16, top - 0.75, facecolor="#e6e6e6", edgecolor=INK, linewidth=0.8, zorder=1))

    def msg(y, label, dashed=False):
        x1, x2 = 1.4, 4.6
        if dashed:
            x1, x2 = 4.6, 1.4
        ax.annotate("", xy=(x2, y), xytext=(x1, y),
                    arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.1,
                                     linestyle="dashed" if dashed else "solid"), zorder=3)
        ax.text((1.4 + 4.6) / 2, y + 0.14, label, ha="center", fontsize=7.6, zorder=3)
        ax.add_patch(Rectangle((4.52, y - 0.18), 0.16, 0.36, facecolor="#e6e6e6", edgecolor=INK, linewidth=0.7, zorder=2))

    steps = [
        "rechercher ligne(texte)", "lignes correspondantes*",
        "sélectionner ligne(id)", "machines de la ligne*",
        "saisir heure d'arrêt(h)", "date et semaine déduites*",
        "démarrer la réparation()", "intervention en cours + chronomètre*",
        "décrire (problème, action, type, pièces)", "enregistré*",
        "terminer()", "demande de confirmation*",
        "confirmer()", "intervention clôturée + durées calculées*",
    ]
    y = 11.35
    for s in steps:
        dashed = s.endswith("*")
        msg(y, s.rstrip("*"), dashed=dashed)
        y -= 0.80

    save(fig, "09-sequence-boite-blanche.png")


# --------------------------------------------------------------------- 10. Pipeline prédictif
def predictive_pipeline():
    fig, ax = plt.subplots(figsize=(12.5, 6.2))
    ax.set_xlim(0, 12.5)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    def box(x, y, w, h, title, lines, fill=FILL):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02",
                                     facecolor=fill, edgecolor=INK, linewidth=1.2, zorder=2))
        ax.text(x + w / 2, y + h - 0.32, title, ha="center", fontsize=9.5, fontweight="bold", zorder=3)
        ty = y + h - 0.66
        for l in lines:
            ax.text(x + w / 2, ty, l, ha="center", fontsize=7.6, zorder=3, style="italic")
            ty -= 0.28
        return (x, y, w, h)

    def arrow(c1, c2, label="", p1="right", p2="left", dashed=False):
        x1, y1, w1, h1 = c1
        x2, y2, w2, h2 = c2
        pt1 = {"right": (x1 + w1, y1 + h1 / 2), "bottom": (x1 + w1 / 2, y1),
               "top": (x1 + w1 / 2, y1 + h1), "left": (x1, y1 + h1 / 2)}[p1]
        pt2 = {"left": (x2, y2 + h2 / 2), "top": (x2 + w2 / 2, y2 + h2),
               "bottom": (x2 + w2 / 2, y2), "right": (x2 + w2, y2 + h2 / 2)}[p2]
        ax.annotate("", xy=pt2, xytext=pt1, arrowprops=dict(
            arrowstyle="-|>", color=INK, linewidth=1.1, linestyle="dashed" if dashed else "solid"), zorder=1)
        if label:
            ax.text((pt1[0] + pt2[0]) / 2, (pt1[1] + pt2[1]) / 2 + 0.16, label,
                    ha="center", fontsize=6.8, zorder=3,
                    bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none"))

    hist = box(0.2, 4.0, 2.0, 1.7, "Historique", ["interventions", "correctives"], fill="#eceef0")
    var = box(2.7, 4.0, 2.1, 1.7, "Variables", ["9 par machine", "à la date D"])
    n1 = box(5.35, 4.55, 2.5, 1.15, "Niveau 1", ["ajustement Weibull", r"$P(\mathrm{panne} \leq h \mid t)$"])
    n2 = box(5.35, 3.05, 2.5, 1.15, "Niveau 2", ["classifieur ML", "si promu champion"])
    score = box(8.35, 4.0, 1.95, 1.7, "Score", [r"$\in [0,1]$", "+ facteurs explicatifs"], fill="#eceef0")
    bands = box(10.75, 4.0, 1.6, 1.7, "Bandes", ["rouge / orange", "vert (seuils réglables)"], fill="#eceef0")
    backtest = box(2.7, 0.4, 3.0, 1.4, "Backtesting", ["origine glissante", r"gain visé $\geq 2\times$"])
    persist = box(6.6, 0.4, 3.2, 1.4, "Persistance", ["table predictions", "+ version du modèle"])

    arrow(hist, var)
    arrow(var, n1)
    arrow(var, n2)
    arrow(n1, score)
    arrow(n2, score)
    arrow(score, bands)
    arrow(var, backtest, p1="bottom", p2="top")
    arrow(backtest, persist, p1="right", p2="left")
    arrow(persist, score, p1="top", p2="bottom", dashed=True)
    ax.text(6.75, 2.35, "évaluation sans fuite temporelle", fontsize=6.8, color=LINE, style="italic")

    save(fig, "10-pipeline-predictif.png")


# --------------------------------------------------------------------- 11. Architecture assistant IA
def assistant_architecture():
    fig, ax = plt.subplots(figsize=(13.0, 9.0))
    ax.set_xlim(0, 13.0)
    ax.set_ylim(0, 9.0)
    ax.axis("off")

    def box(x, y, w, h, title, lines, fill=FILL):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02",
                                     facecolor=fill, edgecolor=INK, linewidth=1.2, zorder=2))
        ax.text(x + w / 2, y + h - 0.35, title, ha="center", fontsize=9.5, fontweight="bold", zorder=3)
        ty = y + h - 0.72
        for l in lines:
            ax.text(x + w / 2, ty, l, ha="center", fontsize=7.8, zorder=3, style="italic")
            ty -= 0.32
        return (x, y, w, h)

    def arrow(p1, p2, label="", dashed=False, label_dx=0.0, label_dy=0.16):
        ax.annotate("", xy=p2, xytext=p1, arrowprops=dict(
            arrowstyle="-|>", color=INK, linewidth=1.1, linestyle="dashed" if dashed else "solid"), zorder=1)
        if label:
            ax.text((p1[0] + p2[0]) / 2 + label_dx, (p1[1] + p2[1]) / 2 + label_dy, label, ha="center", fontsize=7,
                    zorder=3, bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none"))

    question = box(0.3, 6.1, 2.6, 1.6, "Question", ["langage naturel", "(français ou anglais)"], fill="#eceef0")
    reponse = box(0.3, 1.8, 2.6, 1.6, "Réponse", ["+ trace des outils", "appelés"], fill="#eceef0")
    boucle = box(3.6, 3.9, 2.9, 2.0, "Boucle agentique", ["3 tours maximum"])
    modele = box(3.9, 7.4, 2.3, 1.3, "Modèle de langage", ["raisonne, rédige", "ne calcule pas"])
    outils = box(7.3, 3.9, 2.6, 2.0, "Boîte à outils", ["17 outils"])
    bdd = box(10.9, 4.15, 1.7, 1.5, "Base de\ndonnées", ["source unique", "de vérité"], fill="#eceef0")

    arrow((question[0] + question[2], question[1] + question[3] / 2), (boucle[0], boucle[1] + boucle[3] * 0.7))
    arrow((boucle[0] + boucle[2] * 0.3, boucle[1] + boucle[3]), (modele[0] + modele[2] * 0.3, modele[1]), "question")
    arrow((modele[0] + modele[2] * 0.7, modele[1]), (boucle[0] + boucle[2] * 0.7, boucle[1] + boucle[3]),
          "appels d'outils", dashed=True, label_dx=0.55)
    arrow((boucle[0] + boucle[2], boucle[1] + boucle[3] * 0.7), (outils[0], outils[1] + outils[3] * 0.7), "exécution")
    arrow((outils[0], outils[1] + outils[3] * 0.3), (boucle[0] + boucle[2], boucle[1] + boucle[3] * 0.3),
          "résultats réduits", dashed=True)
    arrow((outils[0] + outils[2], outils[1] + outils[3] * 0.7), (bdd[0], bdd[1] + bdd[3] * 0.7), "requêtes", label_dy=0.22)
    arrow((bdd[0], bdd[1] + bdd[3] * 0.3), (outils[0] + outils[2], outils[1] + outils[3] * 0.3),
          "données", dashed=True, label_dy=-0.24)
    arrow((boucle[0], boucle[1] + boucle[3] * 0.25), (reponse[0] + reponse[2], reponse[1] + reponse[3] * 0.5))

    tool_groups = [
        "KPI, Pareto,\ncomparaisons",
        "Recherche de cas\nsimilaires (RAG)",
        "Modes de défaillance,\nanalyse détaillée",
        "Risques prédictifs\ncourants",
    ]
    ty = 3.55
    for t in tool_groups:
        ax.add_patch(Rectangle((7.55, ty - 0.62), 2.1, 0.62, fill=False, edgecolor=INK, linewidth=1.0, zorder=2))
        ax.text(8.6, ty - 0.31, t, ha="center", va="center", fontsize=7, zorder=3)
        ax.plot([8.6, 8.6], [ty, ty - 0.62], color=INK, linewidth=0.8, zorder=1)
        ty -= 0.75

    save(fig, "11-architecture-assistant.png")


# --------------------------------------------------------------------- 12. Diagramme d'activité (import)
def activity_import():
    CX = 5.6  # main-flow column, well clear of the branch column on the left
    fig, ax = plt.subplots(figsize=(9.6, 10.8))
    ax.set_xlim(0, 9.6)
    ax.set_ylim(0, 12.8)
    ax.axis("off")

    def start_end(y, end=False):
        ax.add_patch(plt.Circle((CX, y), 0.16, facecolor="black", edgecolor=INK, linewidth=1.3, zorder=3))
        if end:
            ax.add_patch(plt.Circle((CX, y), 0.24, facecolor="none", edgecolor=INK, linewidth=1.3, zorder=3))

    def action(y, text, w=4.6, h=0.65, x=CX):
        ax.add_patch(FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02",
                                     facecolor=FILL, edgecolor=INK, linewidth=1.1, zorder=2))
        ax.text(x, y, text, ha="center", va="center", fontsize=7.8, zorder=3)
        return (x, y, w, h)

    def diamond(y, text, w=3.4, h=0.85):
        pts = [(CX, y + h / 2), (CX + w / 2, y), (CX, y - h / 2), (CX - w / 2, y)]
        ax.add_patch(plt.Polygon(pts, closed=True, facecolor="white", edgecolor=INK, linewidth=1.1, zorder=2))
        ax.text(CX, y, text, ha="center", va="center", fontsize=7.2, zorder=3)
        return (CX - w / 2, y)  # left vertex, for branching arrows

    def arrow(y1, y2, label="", x=CX):
        ax.annotate("", xy=(x, y2), xytext=(x, y1),
                    arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.1), zorder=1)
        if label:
            ax.text(x + 0.35, (y1 + y2) / 2, label, fontsize=6.6, va="center", zorder=3)

    def branch(left_vertex, box_center_x, text, w=2.7, h=0.75):
        lx, ly = left_vertex
        bx = box_center_x
        ax.add_patch(FancyBboxPatch((bx - w / 2, ly - h / 2), w, h, boxstyle="round,pad=0.02",
                                     facecolor=FILL, edgecolor=INK, linewidth=1.1, zorder=2))
        ax.text(bx, ly, text, ha="center", va="center", fontsize=7.4, zorder=3)
        ax.annotate("", xy=(bx + w / 2, ly), xytext=(lx, ly),
                    arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.1), zorder=1)
        ax.text((lx + bx + w / 2) / 2, ly + 0.20, "non", fontsize=6.6, ha="center", zorder=3)

    start_end(12.4)
    arrow(12.24, 11.75)
    action(11.4, "Déposer le fichier (.xlsx ou .csv)")
    arrow(11.075, 10.55)
    action(10.2, "Détecter le format par signature binaire\n(pas par l'extension)")
    arrow(9.875, 9.35)
    action(9.0, "Rechercher l'en-tête dans les\n15 premières lignes de chaque feuille")
    arrow(8.675, 7.85)
    lv1 = diamond(7.4, "En-tête\ntrouvé ?")
    branch(lv1, 1.55, "Feuille ignorée,\nraison rapportée")
    arrow(6.975, 5.85)
    ax.text(CX + 0.35, 6.4, "oui", fontsize=6.6, va="center")
    action(6.1, "Classer la feuille : catalogue\nou historique, selon les colonnes")
    arrow(5.775, 4.65)
    action(4.9, "Valider chaque ligne\n(dates, heures, machine, ...)")
    arrow(4.575, 3.55)
    lv2 = diamond(3.1, "Ligne\nvalide ?")
    branch(lv2, 1.55, "Rejetée : n° de ligne,\ncolonne, raison")
    arrow(2.675, 1.55)
    ax.text(CX + 0.35, 2.1, "oui", fontsize=6.6, va="center")
    action(1.8, "Créer / mettre à jour\n(catalogue ou intervention)")
    arrow(1.475, 0.65)
    start_end(0.4, end=True)

    save(fig, "12-activite-import.png")


# --------------------------------------------------------------------- 13. Diagramme d'états (intervention)
def state_intervention():
    fig, ax = plt.subplots(figsize=(9.5, 3.4))
    ax.set_xlim(0, 9.5)
    ax.set_ylim(0, 3.4)
    ax.axis("off")

    ax.add_patch(plt.Circle((0.7, 1.7), 0.16, facecolor="black", edgecolor=INK, linewidth=1.2, zorder=3))

    def state(x, y, w, h, title, lines):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03",
                                     facecolor=FILL, edgecolor=INK, linewidth=1.2, zorder=2))
        ax.plot([x, x + w], [y + h - 0.4, y + h - 0.4], color=INK, linewidth=0.8, zorder=2)
        ax.text(x + w / 2, y + h - 0.22, title, ha="center", fontsize=9, fontweight="bold", zorder=3)
        ty = y + h - 0.62
        for l in lines:
            ax.text(x + w / 2, ty, l, ha="left", va="top", fontsize=6.8, zorder=3)
            ty -= 0.26
        return (x, y, w, h)

    in_progress = state(1.6, 0.9, 3.1, 1.6, "in_progress",
                         ["• active_technician_id ≠ NULL", "  (technicien en cours)", "• active_technician_id = NULL", "  (en attente de reprise)"])
    finished = state(6.3, 0.9, 2.7, 1.6, "finished",
                      ["• end_time renseigné", "• durées calculées", "• modifiable, journalisé"])

    ax.annotate("", xy=(1.6, 1.7), xytext=(0.86, 1.7), arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.2))
    ax.annotate("", xy=(6.3, 1.7), xytext=(4.7, 1.7), arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.2))
    ax.text(5.5, 1.9, "clôturer()", ha="center", fontsize=7.6, style="italic")
    ax.annotate("", xy=(4.05, 1.15), xytext=(2.75, 0.62), arrowprops=dict(
        arrowstyle="-|>", color=LINE, linewidth=1.0, connectionstyle="arc3,rad=-0.3"))
    ax.text(3.4, 0.35, "céder() / reprendre()  (auto-transition)", ha="center", fontsize=6.6, style="italic", color=LINE)

    save(fig, "13-etats-intervention.png")


# --------------------------------------------------------------------- 14. Sequence: céder une intervention
def sequence_handover():
    fig, ax = plt.subplots(figsize=(9.5, 5.4))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 6.0)
    ax.axis("off")

    actors = [
        (1.0, "Technicien A"),
        (3.6, "Interface React\n(Intervention.tsx)"),
        (6.3, "API FastAPI\n/api/interventions"),
        (8.9, "Technicien B"),
    ]
    top = 5.5
    bottom = 0.3
    for x, label in actors:
        ax.add_patch(FancyBboxPatch((x - 0.85, top - 0.25), 1.7, 0.5,
                                     boxstyle="round,pad=0.02", facecolor=FILL, edgecolor=INK, linewidth=1.1))
        ax.text(x, top, label, ha="center", va="center", fontsize=8, fontweight="bold")
        ax.plot([x, x], [top - 0.25, bottom], color=LINE, linewidth=1.0, linestyle=(0, (4, 3)))

    def msg(x1, x2, y, label, dashed=False, fs=7.3):
        ax.annotate("", xy=(x2, y), xytext=(x1, y),
                    arrowprops=dict(arrowstyle="-|>", color=INK, linewidth=1.1,
                                     linestyle="dashed" if dashed else "solid"))
        ax.text((x1 + x2) / 2, y + 0.12, label, ha="center", va="bottom", fontsize=fs)

    ux, ix, ax_, bx = 1.0, 3.6, 6.3, 8.9
    msg(ux, ix, 4.75, "fin de poste, demande\nà céder l'intervention")
    msg(ix, ax_, 4.1, "PATCH /interventions/{id}/release")
    msg(ax_, ax_, 3.6, "active_technician_id ← NULL", fs=6.8)
    ax.text(ax_, 3.35, "(l'intervention reste in_progress)", ha="center", fontsize=6.6, style="italic", color=LINE)
    msg(ax_, ix, 2.9, "200 OK", dashed=True)
    ax.text(5.0, 2.4, "— changement d'équipe —", ha="center", fontsize=7.0, style="italic", color=LINE)
    msg(bx, ix, 1.9, "ouvre le journal, sélectionne\nl'intervention en attente")
    msg(ix, ax_, 1.3, "PATCH /interventions/{id}/claim")
    msg(ax_, ax_, 0.8, "active_technician_id ← Technicien B", fs=6.8)
    msg(ax_, ix, 0.3, "200 OK { intervention }", dashed=True)

    save(fig, "14-sequence-cession.png")


# --------------------------------------------------------------------- 15. Planning (Gantt)
def gantt():
    fig, ax = plt.subplots(figsize=(11.0, 4.2))
    weeks = 7
    ax.set_xlim(-0.1, weeks + 0.1)
    ax.set_ylim(0, 6.5)
    ax.axis("off")

    for w in range(weeks + 1):
        ax.plot([w, w], [0.3, 6.3], color=LINE, linewidth=0.6, alpha=0.5, zorder=0)
        if w < weeks:
            ax.text(w + 0.5, 6.5, f"S{w+1}", ha="center", fontsize=8, fontweight="bold")

    phases = [
        ("Analyse & spécification", 0, 1, "#c7ccd1"),
        ("Conception (UML, architecture)", 1, 1, "#c7ccd1"),
        ("Suivi des interventions", 2, 2, FILL),
        ("Tableaux de bord / KPI", 4, 1, FILL),
        ("Module prédictif", 5, 1, FILL),
        ("Assistant IA, imports, sauvegardes, tests, rapport", 6, 1, FILL),
    ]
    bar_h = 0.62
    y = 5.4
    for label, start, dur, fill in phases:
        ax.add_patch(FancyBboxPatch((start, y - bar_h / 2), dur, bar_h, boxstyle="round,pad=0.02",
                                     facecolor=fill, edgecolor=INK, linewidth=1.1, zorder=2))
        ax.text(start - 0.12, y, label, ha="right", va="center", fontsize=8, zorder=3)
        y -= 0.8

    save(fig, "15-planning-gantt.png")


use_case_diagram()
sequence_auth()
sequence_start_intervention()
class_diagram()
deployment_diagram()
use_case_technician()
use_case_admin()
architecture_software()
sequence_record_boite_blanche()
predictive_pipeline()
assistant_architecture()
activity_import()
state_intervention()
sequence_handover()
gantt()
print("done")
