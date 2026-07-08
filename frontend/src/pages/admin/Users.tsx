import { useEffect, useState } from "react";
import { api } from "../../api";
import type { Role, User } from "../../types";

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

  return (
    <div>
      <div className="card">
        <h3>Create user</h3>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(160px, 1fr))", gap: 8 }}>
          <div className="field">
            <label>Full name</label>
            <input value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} />
          </div>
          <div className="field">
            <label>Matricule</label>
            <input placeholder="e.g. 548" value={form.matricule} onChange={(e) => setForm({ ...form, matricule: e.target.value })} />
          </div>
          <div className="field">
            <label>Email</label>
            <input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </div>
          <div className="field">
            <label>Phone</label>
            <input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
          </div>
          <div className="field">
            <label>Password</label>
            <input type="text" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
          </div>
          <div className="field">
            <label>Role</label>
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value as Role })}>
              <option value="technician">technician</option>
              <option value="admin">admin</option>
            </select>
          </div>
        </div>
        {error && <div className="error">{error}</div>}
        <button style={{ marginTop: 12 }} onClick={create} disabled={!form.full_name || !form.email || form.password.length < 6}>
          Create user
        </button>
        <p className="muted">Password must be at least 6 characters.</p>
      </div>

      <div className="card">
        <h3>Users <span className="muted">({users.length})</span></h3>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Name</th>
                <th>Matricule</th>
                <th>Email</th>
                <th>Phone</th>
                <th>Role</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td style={{ cursor: "pointer" }} title="Click to rename" onClick={() => edit(u, "full_name", "Name")}>
                    {u.full_name}
                  </td>
                  <td style={{ cursor: "pointer" }} title="Click to change" onClick={() => edit(u, "matricule", "Matricule")}>
                    {u.matricule ?? <span className="muted">—</span>}
                  </td>
                  <td>{u.email}</td>
                  <td style={{ cursor: "pointer" }} title="Click to change" onClick={() => edit(u, "phone", "Phone")}>
                    {u.phone ?? <span className="muted">—</span>}
                  </td>
                  <td>
                    <select
                      value={u.role}
                      onChange={(e) => run(() => api.patch(`/api/users/${u.id}`, { role: e.target.value }))}
                    >
                      <option value="technician">technician</option>
                      <option value="admin">admin</option>
                    </select>
                  </td>
                  <td>
                    <span className={`badge ${u.is_active ? "ok" : "bad"}`}>{u.is_active ? "active" : "inactive"}</span>
                  </td>
                  <td>
                    <div style={{ display: "flex", gap: 6 }}>
                      <button
                        className="secondary"
                        style={{ minHeight: 34, padding: "4px 10px" }}
                        onClick={() => {
                          const pw = window.prompt(`New password for ${u.full_name} (min 6 chars):`);
                          if (pw) run(() => api.patch(`/api/users/${u.id}`, { password: pw }));
                        }}
                      >
                        Reset password
                      </button>
                      <button
                        className="secondary"
                        style={{ minHeight: 34, padding: "4px 10px" }}
                        onClick={() => run(() => api.patch(`/api/users/${u.id}`, { is_active: !u.is_active }))}
                      >
                        {u.is_active ? "Deactivate" : "Activate"}
                      </button>
                      <button
                        className="danger"
                        style={{ minHeight: 34, padding: "4px 10px" }}
                        onClick={() => {
                          if (window.confirm(`Delete ${u.full_name}? Only possible if they have no interventions.`))
                            run(() => api.delete(`/api/users/${u.id}`));
                        }}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
