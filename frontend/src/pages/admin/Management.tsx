import { useSearchParams } from "react-router-dom";
import Targets from "./Targets";
import Catalogue from "./Catalogue";
import FailureTypes from "./FailureTypes";
import Users from "./Users";
import Import from "./Import";
import Files from "./Files";

const TABS = [
  { key: "targets", label: "Targets", el: <Targets /> },
  { key: "catalogue", label: "Catalogue", el: <Catalogue /> },
  { key: "failure-types", label: "Failure types", el: <FailureTypes /> },
  { key: "users", label: "Users", el: <Users /> },
  { key: "import", label: "Import", el: <Import /> },
  { key: "files", label: "Files & backups", el: <Files /> },
];

/** All admin configuration in one place, one tab per area (?tab=...). */
export default function Management() {
  const [params, setParams] = useSearchParams();
  const tab = params.get("tab") ?? "targets";
  const active = TABS.find((t) => t.key === tab) ?? TABS[0];

  return (
    <div>
      <div className="page-head">
        <div>
          <h2>Management</h2>
          <p className="page-sub">Targets, catalogue, failure types, users and data import</p>
        </div>
      </div>
      <div className="tabs">
        {TABS.map((t) => (
          <button
            key={t.key}
            className={"tab" + (t.key === active.key ? " active" : "")}
            onClick={() => setParams({ tab: t.key })}
          >
            {t.label}
          </button>
        ))}
      </div>
      {active.el}
    </div>
  );
}
