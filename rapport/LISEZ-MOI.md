# Rapport de stage — Yassine SINIF (EMSI · Aptiv Tanger)

Source LaTeX du rapport de stage. Le PDF compilé est `main.pdf`.

---

## 1. Compiler

TeX Live est requis (`texlive-latex-base`, `texlive-latex-recommended`,
`texlive-latex-extra`, `texlive-fonts-recommended`, `texlive-lang-french`).

```bash
cd rapport
pdflatex main && pdflatex main && pdflatex main
```

**Trois passes sont nécessaires** : la première génère le contenu, la deuxième
résout la table des matières / des figures / des tableaux, la troisième stabilise
la numérotation des pages.

Aucun `bibtex` ni `makeindex` n'est nécessaire.

---

## 2. Ajouter les captures d'écran

Toutes les captures vont dans le dossier **`figures/`**, au format **`.png`**.

Tant qu'un fichier est absent, le rapport affiche un **cadre gris pointillé**
indiquant le nom exact attendu. Dès que le fichier est déposé avec le bon nom,
il remplace automatiquement le cadre — **aucune modification du `.tex` n'est
nécessaire**.

### Liste des fichiers attendus

| # | Fichier à déposer | Écran à capturer |
|---|---|---|
| 1 | `figures/login.png` | Page de connexion |
| 2 | `figures/tech-step1.png` | Déclaration d'une panne : choix ligne → machine + heure d'arrêt |
| 3 | `figures/tech-chrono.png` | Réparation en cours, chronomètre affiché |
| 4 | `figures/tech-handover.png` | Passation + bannière « en attente de reprise » |
| 5 | `figures/tech-manual.png` | Saisie manuelle multi-intervenants |
| 6 | `figures/log-list.png` | Journal des interventions (avec filtres) |
| 7 | `figures/log-detail.png` | Détail d'une intervention + piste d'audit |
| 8 | `figures/board-performance.png` | Tableau de bord Performance (KPI + objectifs) |
| 9 | `figures/board-pareto.png` | Graphique de Pareto |
| 10 | `figures/board-failuretypes.png` | Répartition par type de panne |
| 11 | `figures/board-parts.png` | Consommation de pièces de rechange |
| 12 | `figures/board-trend.png` | Tendance hebdomadaire |
| 13 | `figures/mgmt-plant.png` | Management → Plant (arborescence + inspecteur) |
| 14 | `figures/mgmt-targets.png` | Définition des objectifs de KPI |
| 15 | `figures/mgmt-users.png` | Gestion des utilisateurs |
| 16 | `figures/mgmt-data.png` | Import / trace / sauvegardes |
| 17 | `figures/export-excel.png` | Export Excel (bouton + fichier produit) |
| 18 | `figures/profile.png` | Profil utilisateur + statistiques |
| 19 | `figures/risk-board.png` | Onglet « Risque de panne » |
| 20 | `figures/risk-machine.png` | Détail machine + facteurs explicatifs |
| 21 | `figures/risk-config.png` | Réglage seuils + horizon |
| 22 | `figures/models-backtest.png` | Versions de modèles + résultats du backtest |
| 23 | `figures/assistant.png` | Assistant IA : question + réponse |
| 24 | `figures/assistant-trace.png` | Trace des outils appelés |
| 25 | `figures/reports-list.png` | Liste des rapports hebdomadaires |
| 26 | `figures/report-detail.png` | Rapport détaillé + bouton PDF |
| 27 | `figures/i18n-theme.png` | Interface FR / EN (côte à côte si possible) |

### Logos (page de garde)

| Fichier | Contenu |
|---|---|
| `figures/logo_emsi.png` | Logo EMSI |
| `figures/logo_aptiv.png` | Logo Aptiv |

### Conseils de capture

- Capturer en **pleine largeur de fenêtre**, pas la page entière avec les
  barres du navigateur.
- Largeur recommandée : **1600–1920 px**. Les images sont mises à l'échelle sur
  la largeur du texte.
- Le rapport est en **noir et blanc** ; si le thème sombre de l'application rend
  mieux à l'impression, l'utiliser de façon cohérente sur toutes les captures.
- Utiliser des **données anonymisées ou synthétiques** (le générateur intégré à
  la plateforme le permet) — les noms de projets clients et de techniciens sont
  confidentiels.

---

## 3. Champs à compléter avant remise

Ces éléments sont volontairement laissés en pointillés :

| Fichier | Ligne | À compléter |
|---|---|---|
| `00-couverture.tex` | Encadrement | Nom de l'encadrant industriel (Aptiv) |
| `00-couverture.tex` | Encadrement | Nom de l'encadrant pédagogique (EMSI) |
| `00-couverture.tex` | Période | Dates exactes de début et de fin du stage |

À vérifier également :

- **§1.1.1 (Le groupe Aptiv)** — une note de bas de page signale que les données
  corporatives (effectifs, nombre de sites) doivent être actualisées à partir de
  la présentation institutionnelle en vigueur.
- **§1.1.1 C (Organisation du département)** — l'organigramme de la
  figure 1.1 reflète la structure observée ; l'ajuster si l'organisation réelle
  diffère.
- **§1.1.1 A (Valeurs)** — aligner la formulation sur la documentation interne
  du site si elle existe.
- **Chapitre 2, planning** — les six sprints sont décrits en semaines S1 à S6 ;
  y reporter les dates réelles si l'encadrant le demande.

---

## 4. Structure des fichiers

```
rapport/
├── main.tex             préambule, styles, mise en page (tout le paramétrage)
├── 00-couverture.tex    page de garde
├── 01-liminaires.tex    dédicaces, remerciements, résumé, abstract,
│                        abréviations, tables, introduction générale
├── 02-contexte.tex      Chapitre 1 — Contexte général
├── 03-planification.tex Chapitre 2 — Planification (Scrum, backlog, Gantt)
├── 04-release1.tex      Chapitre 3 — Release 1 (traçabilité + KPI)
├── 05-release2.tex      Chapitre 4 — Release 2 (prédictif + IA)
├── 06-conclusion.tex    conclusion générale + webographie
└── figures/             captures d'écran et logos (à déposer)
```

Tous les diagrammes (organigramme, processus existant, cycle Scrum, Gantt, cas
d'utilisation, séquence, classes, architecture, pipeline prédictif, architecture
de l'assistant) sont **dessinés en TikZ dans les sources** : ils sont donc
vectoriels, modifiables, et ne dépendent d'aucun fichier externe.

---

## 5. Charte graphique

Le document est en **niveaux de gris uniquement** — aucune couleur. Les nuances
sont définies en un seul endroit, au début de `main.tex` :

```latex
\definecolor{ink}{gray}{0.08}       % texte
\definecolor{inksoft}{gray}{0.35}   % gris de lecture
\definecolor{inkfaint}{gray}{0.55}  % gris discret
\definecolor{rule}{gray}{0.72}      % filets
\definecolor{band}{gray}{0.93}      % fonds de tableau
\definecolor{bandsoft}{gray}{0.965} % fonds très clairs
```

Modifier ces six lignes suffit à changer l'ensemble du rendu.
