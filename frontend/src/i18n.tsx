// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

/**
 * Bilingual UI (English / French).
 *
 * The plant floor in Casablanca works in French; the platform is authored in
 * English. Rather than a translation library, this is a plain dictionary keyed
 * by a stable English-ish id — one file to hand to a reviewer, no runtime
 * parsing, no bundle weight. A missing French key falls back to the English
 * string, so a half-finished translation degrades to English instead of
 * showing a raw key to a supervisor.
 *
 * Login is deliberately always English (it is the one screen shown before we
 * know who the user is); the language is switched from the dock's account menu
 * and persisted per browser.
 */

export type Lang = "en" | "fr";

const KEY = "ui-lang";

/** English is the source of truth: every id below exists here. */
const EN = {
  // ---- dock / navigation
  "nav.board": "Board",
  "nav.assist": "Assist",
  "nav.log": "Log",
  "nav.manage": "Manage",
  "nav.repair": "Repair",
  "nav.manual": "Manual",
  "nav.history": "History",
  "menu.profile": "Profile",
  "menu.darkMode": "Dark mode",
  "menu.lightMode": "Light mode",
  "menu.language": "Français",
  "menu.logout": "Log out",

  // ---- common
  "common.all": "All",
  "common.save": "Save",
  "common.cancel": "Cancel",
  "common.close": "Close",
  "common.delete": "Delete",
  "common.rename": "Rename",
  "common.add": "Add",
  "common.edit": "Edit",
  "common.search": "Search",
  "common.loading": "Loading…",
  "common.from": "From",
  "common.to": "To",
  "common.date": "Date",
  "common.month": "Month",
  "common.project": "Project",
  "common.line": "Line",
  "common.equipment": "Equipment",
  "common.machine": "Machine",
  "common.technician": "Technician",
  "common.status": "Status",
  "common.type": "Type",
  "common.failure": "Failure",
  "common.none": "—",
  "common.retry": "Try again",
  "common.download": "Download",

  // ---- board / KPIs
  "board.period": "Period",
  "board.byMonth": "By month",
  "board.customRange": "Custom range",
  "board.time": "Time",
  "board.scope": "Scope",
  "board.performance": "Performance",
  "board.failureRisk": "Failure risk",
  "board.interventions": "Interventions",
  "board.availability": "Availability",
  "board.mttr": "MTTR",
  "board.mtbf": "MTBF",
  "board.downtime": "Downtime",
  "board.selectedPeriod": "selected period",
  "board.vsPlanned": "vs planned time (approx.)",
  "board.meanRepair": "mean time to repair",
  "board.meanBetween": "mean time between failures",
  "board.machineStopped": "machine stopped",
  "board.kpisPerProject": "KPIs per project — vs target",
  "board.noInterventions": "No interventions in this period",
  "board.noInterventionsHint": "Try a different month or date range.",
  "board.pareto": "Pareto — downtime by machine",
  "board.paretoSub": "Machines ranked by total hours stopped",
  "board.failureTypes": "Most frequent failure types",
  "board.failureTypesSub": "Failure categories by number of interventions",
  "board.spareParts": "Spare parts consumed",
  "board.trend": "{n}-week trend",
  "board.plannedH": "Planned h",
  "board.downtimeH": "Downtime (h)",
  "board.downtimeRate": "Downtime rate",

  // ---- risk
  "risk.machinesScored": "Machines scored",
  "risk.activeMachines": "active machines",
  "risk.high": "High risk",
  "risk.medium": "Medium risk",
  "risk.low": "Low risk",
  "risk.actThisWeek": "act this week",
  "risk.keepWatching": "keep watching",
  "risk.healthy": "healthy",
  "risk.recompute": "Recompute now",
  "risk.scoring": "Scoring…",
  "risk.title": "Failure risk — next {n} days",
  "risk.noPredictions": "No predictions yet",
  "risk.score": "Score",
  "risk.sinceLast": "Since last",
  "risk.topFactor": "Top factor",

  // ---- interventions / log
  "log.subtitleAdmin": "All technicians' interventions — Open to inspect, Correct to fix (audited)",
  "log.subtitleTech": "Your recorded interventions",
  "log.manualEntry": "Manual entry",
  "log.loaded": "{n} loaded",
  "log.more": "more",
  "log.stopTime": "Stop time",
  "log.repairTime": "Repair time",
  "log.open": "Open",
  "log.correct": "Correct",
  "log.corrective": "Corrective",
  "log.preventive": "Preventive",
  "log.finished": "finished",
  "log.inProgress": "in progress",
  "log.whoWhen": "Who & when",
  "log.noMatch": "No interventions match the filters",
  "log.noMatchHint": "Try widening the date range or clearing a filter.",
  "log.loadMore": "Load {n} more",
  "log.allLoaded": "All {n} interventions loaded.",

  // ---- management
  "mgmt.plant": "Plant",
  "mgmt.users": "Users",
  "mgmt.data": "Data",
  "mgmt.reports": "Reports",
  "mgmt.projects": "Projects",
  "mgmt.lines": "Lines",
  "mgmt.machines": "Machines",
  "mgmt.globalTargets": "Global targets",
  "mgmt.failureTypes": "Failure types",
  "mgmt.filterColumns": "Filter the columns…",
  "mgmt.selectProject": "Select a project.",
  "mgmt.selectLine": "Select a line.",
  "mgmt.addProject": "Add project",
  "mgmt.addLine": "Add line",
  "mgmt.addMachine": "Add machine",
  "mgmt.noLines": "No lines here yet.",
  "mgmt.noMachines": "No machines here yet.",
  "mgmt.kpiTargets": "KPI targets — this scope",
  "mgmt.setTargets": "Set targets",
  "mgmt.updateTargets": "Update targets",
  "mgmt.clear": "Clear",
  "mgmt.scopeRule": "Most specific scope wins: machine > line > project > global.",
  "mgmt.shiftsDay": "Shifts/day",
  "mgmt.hoursShift": "Hours/shift",
  "mgmt.serial": "Serial №",
  "mgmt.manufacturer": "Manufacturer",
  "mgmt.model": "Model",
  "mgmt.notes": "Notes",
  "mgmt.saveMachine": "Save machine",
  "mgmt.retire": "Retire",
  "mgmt.reactivate": "Reactivate",
  "mgmt.retired": "retired",
  "mgmt.noTarget": "No KPI target set for this line",

  // ---- data
  "data.backupOk": "Backup ok",
  "data.backupOverdue": "Backup overdue",
  "data.lastOperation": "last operation",
  "data.import": "Import",
  "data.importTitle": "Import your Excel file",
  "data.importSub": "Upload your maintenance workbook (.xlsx) — just as you keep it",
  "data.dropzone": "Drop your workbook here, or click to browse",
  "data.export": "Export",
  "data.exportSub": "Excel extracts for the month you pick",
  "data.kpiReport": "KPI report",
  "data.dangerZone": "Danger zone",
  "data.deleteAll": "Delete all data",
  "data.imports": "Imports",
  "data.exports": "Exports",
  "data.backups": "Backups",
  "data.importSubAny": "Excel (.xlsx) or CSV — the sheets and columns are detected for you",
  "data.dropzoneHint": "Any sheet order · unknown columns ignored · duplicates skipped · technicians created from matricule",
  "data.check": "Check file",
  "data.checking": "Checking…",
  "data.importing": "Importing…",
  "data.clear": "Clear",
  "data.dryRunBanner": "Dry run — nothing was written. Press Import to apply.",
  "data.whatWasRead": "What was read from your file",
  "data.sheet": "Sheet",
  "data.role": "Used as",
  "data.headerRow": "Header row",
  "data.columnsFound": "Columns matched",
  "data.rows": "Rows",
  "data.roleEquipment": "Machine catalogue",
  "data.roleInterventions": "Interventions history",
  "data.roleIgnored": "Not used",
  "data.ignoredColumns": "Ignored columns",
  "data.machines": "Machines",
  "data.interventions": "Interventions",
  "data.created": "imported",
  "data.updated": "updated",
  "data.duplicates": "already present",
  "data.rejected": "rejected",
  "data.repaired": "fixed with a default",
  "data.blank": "blank rows",
  "data.problemRow": "Row",
  "data.problemColumn": "Column",
  "data.problemValue": "Value found",
  "data.problemReason": "Why it was refused",
  "data.noProblems": "Every row was accepted",
  "data.structureTitle": "What your file must contain",

  // ---- assistant
  "assist.subtitle": "Ask why — diagnoses are built from your own intervention history, never invented",
  "assist.newConversation": "New conversation",
  "assist.placeholder": "Ask about a machine, a bad week, a recurring problem… (English or French)",
  "assist.send": "Send",
  "assist.thinking": "Analyzing — consulting the intervention data",
  "assist.notConfigured": "AI assistant is not configured",
  "assist.basedOn": "Based on {n} data lookup",
  "assist.basedOnPlural": "Based on {n} data lookups",

  // ---- reports
  "reports.generate": "Generate for last week",
  "reports.generating": "Generating… (up to ~30 s)",
  "reports.none": "No reports yet",
  "reports.noneHint": "The first report appears automatically next Monday — or press “Generate for last week” now.",
  "reports.week": "Week {cw} · {year}",
  "reports.aiNarrative": "AI narrative",
  "reports.dataOnly": "data only",
  "reports.downloadPdf": "Download PDF",
  "reports.allReports": "All reports",
  "reports.summary": "Summary",
  "reports.wentWell": "Went well",
  "reports.needsAttention": "Needs attention",
  "reports.recommended": "Recommended actions",
  "reports.perProject": "KPIs per project",
  "reports.toWatch": "Machines to watch",

  // ---- profile
  "profile.subtitle": "Your account details",
  "profile.edit": "Edit profile",
  "profile.email": "Email",
  "profile.phone": "Phone",
  "profile.memberSince": "Member since",
  "profile.role": "Role",
  "profile.administrator": "Administrator",
  "profile.technicianRole": "Technician",
  "profile.fullName": "Full name",
  "profile.newPassword": "New password (optional)",
  "profile.saveChanges": "Save changes",
  "profile.changePassword": "Change password",
  "profile.recent": "Recent interventions",

  // ---- intervention flow
  "iv.newIntervention": "Pick the machine and when it stopped, then start the chronometer.",
  "iv.whichMachine": "Which machine",
  "iv.whenBrokeDown": "When the machine broke down",
  "iv.whatHappened": "What happened",
  "iv.startRepair": "Start Repair",
  "iv.inProgress": "Repair in progress",
  "iv.handOver": "Hand over",
  "iv.finish": "Finish",
  "iv.problemDescription": "Problem description — cause",
  "iv.actionTaken": "Action taken",
  "iv.spareParts": "Spare parts used",
  "iv.failureCategory": "Failure category — for KPI grouping",
  "iv.typeOfIntervention": "Type of intervention",
} as const;

export type MessageId = keyof typeof EN;

/** French overrides. Any id omitted here falls back to the English string. */
const FR: Partial<Record<MessageId, string>> = {
  "nav.board": "Tableau",
  "nav.assist": "Assistant",
  "nav.log": "Journal",
  "nav.manage": "Gestion",
  "nav.repair": "Réparation",
  "nav.manual": "Manuel",
  "nav.history": "Historique",
  "menu.profile": "Profil",
  "menu.darkMode": "Mode sombre",
  "menu.lightMode": "Mode clair",
  "menu.language": "English",
  "menu.logout": "Déconnexion",

  "common.all": "Tous",
  "common.save": "Enregistrer",
  "common.cancel": "Annuler",
  "common.close": "Fermer",
  "common.delete": "Supprimer",
  "common.rename": "Renommer",
  "common.add": "Ajouter",
  "common.edit": "Modifier",
  "common.search": "Rechercher",
  "common.loading": "Chargement…",
  "common.from": "Du",
  "common.to": "Au",
  "common.date": "Date",
  "common.month": "Mois",
  "common.project": "Projet",
  "common.line": "Ligne",
  "common.equipment": "Équipement",
  "common.machine": "Machine",
  "common.technician": "Technicien",
  "common.status": "Statut",
  "common.type": "Type",
  "common.failure": "Panne",
  "common.retry": "Réessayer",
  "common.download": "Télécharger",

  "board.period": "Période",
  "board.byMonth": "Par mois",
  "board.customRange": "Période personnalisée",
  "board.time": "Temps",
  "board.scope": "Périmètre",
  "board.performance": "Performance",
  "board.failureRisk": "Risque de panne",
  "board.interventions": "Interventions",
  "board.availability": "Disponibilité",
  "board.mttr": "MTTR",
  "board.mtbf": "MTBF",
  "board.downtime": "Arrêt",
  "board.selectedPeriod": "période sélectionnée",
  "board.vsPlanned": "vs temps planifié (approx.)",
  "board.meanRepair": "temps moyen de réparation",
  "board.meanBetween": "temps moyen entre pannes",
  "board.machineStopped": "machine arrêtée",
  "board.kpisPerProject": "KPI par projet — vs objectif",
  "board.noInterventions": "Aucune intervention sur cette période",
  "board.noInterventionsHint": "Essayez un autre mois ou une autre plage de dates.",
  "board.pareto": "Pareto — arrêts par machine",
  "board.paretoSub": "Machines classées par heures d'arrêt totales",
  "board.failureTypes": "Types de pannes les plus fréquents",
  "board.failureTypesSub": "Catégories de pannes par nombre d'interventions",
  "board.spareParts": "Pièces de rechange consommées",
  "board.trend": "Tendance sur {n} semaines",
  "board.plannedH": "H planifiées",
  "board.downtimeH": "Arrêt (h)",
  "board.downtimeRate": "Taux d'arrêt",

  "risk.machinesScored": "Machines évaluées",
  "risk.activeMachines": "machines actives",
  "risk.high": "Risque élevé",
  "risk.medium": "Risque moyen",
  "risk.low": "Risque faible",
  "risk.actThisWeek": "agir cette semaine",
  "risk.keepWatching": "à surveiller",
  "risk.healthy": "sain",
  "risk.recompute": "Recalculer",
  "risk.scoring": "Calcul…",
  "risk.title": "Risque de panne — {n} prochains jours",
  "risk.noPredictions": "Aucune prédiction pour le moment",
  "risk.score": "Score",
  "risk.sinceLast": "Depuis la dernière",
  "risk.topFactor": "Facteur principal",

  "log.subtitleAdmin": "Interventions de tous les techniciens — Ouvrir pour consulter, Corriger pour modifier (audité)",
  "log.subtitleTech": "Vos interventions enregistrées",
  "log.manualEntry": "Saisie manuelle",
  "log.loaded": "{n} chargées",
  "log.more": "plus",
  "log.stopTime": "Heure d'arrêt",
  "log.repairTime": "Temps de réparation",
  "log.open": "Ouvrir",
  "log.correct": "Corriger",
  "log.corrective": "Corrective",
  "log.preventive": "Préventive",
  "log.finished": "terminée",
  "log.inProgress": "en cours",
  "log.whoWhen": "Qui & quand",
  "log.noMatch": "Aucune intervention ne correspond aux filtres",
  "log.noMatchHint": "Élargissez la plage de dates ou retirez un filtre.",
  "log.loadMore": "Charger {n} de plus",
  "log.allLoaded": "Les {n} interventions sont chargées.",

  "mgmt.plant": "Usine",
  "mgmt.users": "Utilisateurs",
  "mgmt.data": "Données",
  "mgmt.reports": "Rapports",
  "mgmt.projects": "Projets",
  "mgmt.lines": "Lignes",
  "mgmt.machines": "Machines",
  "mgmt.globalTargets": "Objectifs globaux",
  "mgmt.failureTypes": "Types de pannes",
  "mgmt.filterColumns": "Filtrer les colonnes…",
  "mgmt.selectProject": "Sélectionnez un projet.",
  "mgmt.selectLine": "Sélectionnez une ligne.",
  "mgmt.addProject": "Ajouter un projet",
  "mgmt.addLine": "Ajouter une ligne",
  "mgmt.addMachine": "Ajouter une machine",
  "mgmt.noLines": "Aucune ligne pour l'instant.",
  "mgmt.noMachines": "Aucune machine pour l'instant.",
  "mgmt.kpiTargets": "Objectifs KPI — ce périmètre",
  "mgmt.setTargets": "Définir les objectifs",
  "mgmt.updateTargets": "Mettre à jour",
  "mgmt.clear": "Effacer",
  "mgmt.scopeRule": "Le périmètre le plus précis l'emporte : machine > ligne > projet > global.",
  "mgmt.shiftsDay": "Équipes/jour",
  "mgmt.hoursShift": "Heures/équipe",
  "mgmt.serial": "N° de série",
  "mgmt.manufacturer": "Fabricant",
  "mgmt.model": "Modèle",
  "mgmt.notes": "Notes",
  "mgmt.saveMachine": "Enregistrer",
  "mgmt.retire": "Retirer",
  "mgmt.reactivate": "Réactiver",
  "mgmt.retired": "retirée",
  "mgmt.noTarget": "Aucun objectif KPI défini pour cette ligne",

  "data.backupOk": "Sauvegarde OK",
  "data.backupOverdue": "Sauvegarde en retard",
  "data.lastOperation": "dernière opération",
  "data.import": "Importer",
  "data.importTitle": "Importez votre fichier Excel",
  "data.importSub": "Téléversez votre classeur de maintenance (.xlsx) — tel que vous le tenez",
  "data.dropzone": "Déposez votre classeur ici, ou cliquez pour parcourir",
  "data.export": "Exporter",
  "data.exportSub": "Extractions Excel pour le mois choisi",
  "data.kpiReport": "Rapport KPI",
  "data.dangerZone": "Zone dangereuse",
  "data.deleteAll": "Supprimer toutes les données",
  "data.imports": "Imports",
  "data.exports": "Exports",
  "data.backups": "Sauvegardes",
  "data.importSubAny": "Excel (.xlsx) ou CSV — les feuilles et les colonnes sont détectées pour vous",
  "data.dropzoneHint": "Ordre des feuilles libre · colonnes inconnues ignorées · doublons écartés · techniciens créés depuis le matricule",
  "data.check": "Vérifier le fichier",
  "data.checking": "Vérification…",
  "data.importing": "Import en cours…",
  "data.clear": "Effacer",
  "data.dryRunBanner": "Simulation — rien n'a été écrit. Appuyez sur Importer pour appliquer.",
  "data.whatWasRead": "Ce qui a été lu dans votre fichier",
  "data.sheet": "Feuille",
  "data.role": "Utilisée comme",
  "data.headerRow": "Ligne d'en-tête",
  "data.columnsFound": "Colonnes reconnues",
  "data.rows": "Lignes",
  "data.roleEquipment": "Catalogue machines",
  "data.roleInterventions": "Historique interventions",
  "data.roleIgnored": "Non utilisée",
  "data.ignoredColumns": "Colonnes ignorées",
  "data.machines": "Machines",
  "data.interventions": "Interventions",
  "data.created": "importées",
  "data.updated": "mises à jour",
  "data.duplicates": "déjà présentes",
  "data.rejected": "refusées",
  "data.repaired": "corrigées par défaut",
  "data.blank": "lignes vides",
  "data.problemRow": "Ligne",
  "data.problemColumn": "Colonne",
  "data.problemValue": "Valeur trouvée",
  "data.problemReason": "Motif du refus",
  "data.noProblems": "Toutes les lignes ont été acceptées",
  "data.structureTitle": "Ce que votre fichier doit contenir",

  "assist.subtitle": "Demandez pourquoi — les diagnostics viennent de votre propre historique, jamais inventés",
  "assist.newConversation": "Nouvelle conversation",
  "assist.placeholder": "Posez une question sur une machine, une mauvaise semaine, un problème récurrent…",
  "assist.send": "Envoyer",
  "assist.thinking": "Analyse — consultation des données d'intervention",
  "assist.notConfigured": "L'assistant IA n'est pas configuré",
  "assist.basedOn": "Basé sur {n} consultation",
  "assist.basedOnPlural": "Basé sur {n} consultations",

  "reports.generate": "Générer la semaine dernière",
  "reports.generating": "Génération… (jusqu'à ~30 s)",
  "reports.none": "Aucun rapport pour l'instant",
  "reports.noneHint": "Le premier rapport apparaîtra automatiquement lundi prochain — ou générez-le maintenant.",
  "reports.week": "Semaine {cw} · {year}",
  "reports.aiNarrative": "Analyse IA",
  "reports.dataOnly": "données seules",
  "reports.downloadPdf": "Télécharger le PDF",
  "reports.allReports": "Tous les rapports",
  "reports.summary": "Synthèse",
  "reports.wentWell": "Points positifs",
  "reports.needsAttention": "Points d'attention",
  "reports.recommended": "Actions recommandées",
  "reports.perProject": "KPI par projet",
  "reports.toWatch": "Machines à surveiller",

  "profile.subtitle": "Les informations de votre compte",
  "profile.edit": "Modifier le profil",
  "profile.email": "E-mail",
  "profile.phone": "Téléphone",
  "profile.memberSince": "Membre depuis",
  "profile.role": "Rôle",
  "profile.administrator": "Administrateur",
  "profile.technicianRole": "Technicien",
  "profile.fullName": "Nom complet",
  "profile.newPassword": "Nouveau mot de passe (optionnel)",
  "profile.saveChanges": "Enregistrer",
  "profile.changePassword": "Changer le mot de passe",
  "profile.recent": "Interventions récentes",

  "iv.newIntervention": "Choisissez la machine et l'heure d'arrêt, puis démarrez le chronomètre.",
  "iv.whichMachine": "Quelle machine",
  "iv.whenBrokeDown": "Quand la machine est tombée en panne",
  "iv.whatHappened": "Ce qui s'est passé",
  "iv.startRepair": "Démarrer la réparation",
  "iv.inProgress": "Réparation en cours",
  "iv.handOver": "Passer le relais",
  "iv.finish": "Terminer",
  "iv.problemDescription": "Description du problème — cause",
  "iv.actionTaken": "Action effectuée",
  "iv.spareParts": "Pièces utilisées",
  "iv.failureCategory": "Catégorie de panne — pour le regroupement KPI",
  "iv.typeOfIntervention": "Type d'intervention",
};

const DICTS: Record<Lang, Partial<Record<MessageId, string>>> = { en: EN, fr: FR };

type Translate = (id: MessageId, vars?: Record<string, string | number>) => string;

const LangContext = createContext<{ lang: Lang; setLang: (l: Lang) => void; t: Translate }>({
  lang: "en",
  setLang: () => {},
  t: (id) => EN[id],
});

function detect(): Lang {
  try {
    const stored = localStorage.getItem(KEY);
    if (stored === "fr" || stored === "en") return stored;
    // First visit: follow the browser, since this plant is largely French.
    if (navigator.language?.toLowerCase().startsWith("fr")) return "fr";
  } catch {
    /* private mode — fall through to English */
  }
  return "en";
}

export function LangProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(detect);

  useEffect(() => {
    document.documentElement.lang = lang;
    try {
      localStorage.setItem(KEY, lang);
    } catch {
      /* not persisted — the session still works */
    }
  }, [lang]);

  const setLang = useCallback((l: Lang) => setLangState(l), []);

  const t = useCallback<Translate>(
    (id, vars) => {
      let text: string = DICTS[lang][id] ?? EN[id] ?? id;
      if (vars) {
        for (const [k, v] of Object.entries(vars)) text = text.replace(`{${k}}`, String(v));
      }
      return text;
    },
    [lang],
  );

  const value = useMemo(() => ({ lang, setLang, t }), [lang, setLang, t]);
  return <LangContext.Provider value={value}>{children}</LangContext.Provider>;
}

/** `const { t, lang, setLang } = useI18n()` — the only way pages read copy. */
export function useI18n() {
  return useContext(LangContext);
}
