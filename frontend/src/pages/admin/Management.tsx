import { useSearchParams } from "react-router-dom";
import Targets from "./Targets";
import Catalogue from "./Catalogue";
import FailureTypes from "./FailureTypes";
import Users from "./Users";
import Import from "./Import";
import Files from "./Files";
import { PageHeader, Segmented } from "../../ui";

const TABS = [
  { key: "targets", label: "🎯 Targets", el: <Targets />,
    desc: "KPI targets the dashboard compares against — global, or per project / line / machine (the most specific wins)." },
  { key: "catalogue", label: "🏭 Catalogue", el: <Catalogue />,
    desc: "Projects → lines → machines. Rename in place; renames propagate to all history automatically." },
  { key: "failure-types", label: "⚡ Failure types", el: <FailureTypes />,
    desc: "The failure categories technicians pick from. Renaming a type updates every intervention that uses it." },
  { key: "users", label: "👥 Users", el: <Users />,
    desc: "Accounts and roles. Deactivating a user keeps their history but blocks their login." },
  { key: "import", label: "📥 Import", el: <Import />,
    desc: "Load the Excel workbook (equipment + history, with spare-parts columns) or an equipment CSV." },
  { key: "files", label: "🗄️ Files & backups", el: <Files />,
    desc: "Trace of every import/export and the automated ML self-checks, plus the nightly database backups." },
];

/** All admin configuration in one place, one tab per area (?tab=...). */
export default function Management() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") ?? "targets";
  const active = TABS.find((t) => t.key === tab) ?? TABS[0];

  return (
    <>
      <PageHeader title="Management" subtitle="Targets, catalogue, failure types, users and data import" />

      <div className="stack-sm">
        <Segmented
          size="lg"
          value={active.key}
          options={TABS.map((t) => ({ value: t.key, label: t.label }))}
          onChange={(key) => setParams({ tab: key })}
          ariaLabel="Management section"
        />
        <p className="muted">{active.desc}</p>
      </div>

      {active.el}
    </>
  );
}
