import { PageHeader } from "../../ui";
import ManagementSection from "./ManagementSection";
import Users from "./Users";

/** User accounts and roles. */
export default function ManagementUsers() {
  return (
    <ManagementSection>
      <PageHeader title="Users" subtitle="Accounts, roles and access" />
      <Users />
    </ManagementSection>
  );
}
