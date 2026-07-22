import { PageHeader } from "../../ui";
import ManagementSection from "./ManagementSection";
import Catalogue from "./Catalogue";
import Targets from "./Targets";
import FailureTypes from "./FailureTypes";

/**
 * Plant configuration in one page: the catalogue (projects → lines → machines),
 * the KPI targets the dashboard compares against, and the failure-type
 * vocabulary technicians pick from. These three used to be separate tabs, but
 * they all describe the same thing — the plant — so they live together now.
 */
export default function ManagementPlant() {
  return (
    <ManagementSection>
      <PageHeader title="Plant" subtitle="Catalogue, KPI targets and failure types" />

      <section className="mgmt-block">
        <h2 className="mgmt-block-title">🏭 Catalogue</h2>
        <Catalogue />
      </section>

      <section className="mgmt-block">
        <h2 className="mgmt-block-title">🎯 KPI targets</h2>
        <p className="muted mgmt-block-sub">
          The dashboard flags each KPI green or red against these. Most specific scope wins:
          equipment &gt; line &gt; project &gt; global.
        </p>
        <Targets />
      </section>

      <section className="mgmt-block">
        <h2 className="mgmt-block-title">⚡ Failure types</h2>
        <FailureTypes />
      </section>
    </ManagementSection>
  );
}
