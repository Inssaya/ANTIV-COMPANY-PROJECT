import { useEffect, useState } from "react";
import { api } from "../../api";
import type { Role, User } from "../../types";
import { Button, Card, DataTable, Pill, Select, TextInput, type Column } from "../../ui";

/** Admin user management: create, edit, set role, activate/deactivate, delete. */
export default function Users() {
  const [users, setUsers] = useState<User[]>([]);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ full_name: "", matricule: "", email: "", phone: "", password: "", role: "technician" as Role });

  const load = () => api.get<User[]>("/api/users").then(setUsers).catch((e) => setError(e.message));
  useEffect(() => {
    load();
  }, []);

  const run = async (fn: () => Promise<unknown>) => {
    setError("");
    try {
      await fn();
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Operation failed");
    }
  };

  const create = () =>
    run(async () => {
      await api.post("/api/users", {
        ...form,
        matricule: form.matricule.trim() || null,
        phone: form.phone.trim() || null,
      });
      setForm({ full_name: "", matricule: "", email: "", phone: "", password: "", role: "technician" });
    });

  const edit = (u: User, field: "full_name" | "matricule" | "phone", label: string) => {
    const v = window.prompt(`${label} for ${u.full_name}:`, (u[field] as string) ?? "");
    if (v !== null) run(() => api.patch(`/api/users/${u.id}`, { [field]: v }));
  };

  const columns: Column<User>[] = [
    {
      key: "name",
      header: "Name",
      render: (u) => (
        <span style={{ cursor: "pointer" }} title="Click to rename" onClick={() => edit(u, "full_name", "Name")}>
          {u.full_name}
        </span>
      ),
    },
    {
      key: "matricule",
      header: "Matricule",
      render: (u) => (
        <span style={{ cursor: "pointer" }} title="Click to change" onClick={() => edit(u, "matricule", "Matricule")}>
          {u.matricule ?? <span className="muted">—</span>}
        </span>
      ),
    },
    { key: "email", header: "Email", render: (u) => u.email },
    {
      key: "phone",
      header: "Phone",
      render: (u) => (
        <span style={{ cursor: "pointer" }} title="Click to change" onClick={() => edit(u, "phone", "Phone")}>
          {u.phone ?? <span className="muted">—</span>}
        </span>
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (u) => (
        <select
          aria-label={`Role for ${u.full_name}`}
          value={u.role}
          onChange={(e) => run(() => api.patch(`/api/users/${u.id}`, { role: e.target.value }))}
        >
          <option value="technician">technician</option>
          <option value="admin">admin</option>
        </select>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (u) => <Pill tone={u.is_active ? "success" : "danger"}>{u.is_active ? "active" : "inactive"}</Pill>,
    },
    {
      key: "actions",
      header: "",
      align: "right",
      render: (u) => (
        <div className="row-actions">
          <Button
            size="sm"
            onClick={() => {
              const pw = window.prompt(`New password for ${u.full_name} (min 6 chars):`);
              if (pw) run(() => api.patch(`/api/users/${u.id}`, { password: pw }));
            }}
          >
            Reset password
          </Button>
          <Button size="sm" onClick={() => run(() => api.patch(`/api/users/${u.id}`, { is_active: !u.is_active }))}>
            {u.is_active ? "Deactivate" : "Activate"}
          </Button>
          <Button
            size="sm"
            variant="danger-outline"
            onClick={() => {
              if (window.confirm(`Delete ${u.full_name}? Only possible if they have no interventions.`))
                run(() => api.delete(`/api/users/${u.id}`));
            }}
          >
            Delete
          </Button>
        </div>
      ),
    },
  ];

  return (
    <>
      <Card title="Create user" subtitle="Password must be at least 6 characters">
        <div className="grid grid-tiles">
          <TextInput label="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          <TextInput label="Matricule" placeholder="e.g. 548" value={form.matricule} onChange={(e) => setForm({ ...form, matricule: e.target.value })} />
          <TextInput type="email" label="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <TextInput label="Phone" value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
          <TextInput label="Password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          <Select label="Role" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
            <option value="technician">technician</option>
            <option value="admin">admin</option>
          </Select>
        </div>
        {error && <div className="error" style={{ marginTop: "var(--space-4)" }}>{error}</div>}
        <div className="row" style={{ marginTop: "var(--space-4)" }}>
          <Button
            variant="primary"
            icon="plus"
            onClick={create}
            disabled={!form.full_name || !form.email || form.password.length < 6}
          >
            Create user
          </Button>
        </div>
      </Card>

      <Card title={<>Users <span className="muted">({users.length})</span></>}>
        <DataTable columns={columns} rows={users} rowKey={(u) => u.id} />
      </Card>
    </>
  );
}
