import { PageHeader } from "../../ui";
import ManagementSection from "./ManagementSection";
import Import from "./Import";
import Files from "./Files";

/**
 * Data in and data out, in one page. Import the workbook / CSV at the top; the
 * dated trace of every import, export and nightly backup right below it — so the
 * effect of an import shows up in the same screen you triggered it from.
 */
export default function ManagementData() {
  return (
    <ManagementSection>
      <PageHeader title="Data" subtitle="Import the catalogue and history, and trace every import, export and backup" />

      <section className="mgmt-block">
        <h2 className="mgmt-block-title">📥 Import</h2>
        <Import />
      </section>

      <section className="mgmt-block">
        <h2 className="mgmt-block-title">🗄️ Files &amp; backups</h2>
        <Files />
      </section>
    </ManagementSection>
  );
}
