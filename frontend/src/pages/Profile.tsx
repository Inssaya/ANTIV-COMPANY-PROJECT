import { useEffect, useRef, useState } from "react";
import { api, getToken } from "../api";
import { useAuth } from "../auth";
import AuthImage from "../components/AuthImage";
import type { ProfileStats } from "../types";
import { formatDuration, formatHours, formatLocal } from "../util";

export default function Profile() {
  const { user, refresh } = useAuth();
  const [editing, setEditing] = useState(false);
  // Cache-buster so a freshly uploaded photo is re-fetched.
  const [photoVersion, setPhotoVersion] = useState(0);

  if (!user) return null;
  const isAdmin = user.role === "admin";
  const initials = user.full_name.split(/\s+/).slice(0, 2).map((s) => s[0]?.toUpperCase()).join("");

  return (
    <div>
      <div className="page-head">
        <div>
          <h2>Profile</h2>
          <p className="page-sub">Your account details</p>
        </div>
        {!editing && <button className="secondary" onClick={() => setEditing(true)}>Edit profile</button>}
      </div>

      <div className="card">
        <div style={{ display: "flex", gap: 16, alignItems: "center" }}>
          <div className="avatar">
            {user.has_photo ? (
              <AuthImage src={`/api/profile/me/photo?v=${photoVersion}`} alt={user.full_name} fallback={<span>{initials}</span>} />
            ) : (
              <span>{initials}</span>
            )}
          </div>
          <div>
            <h2 style={{ margin: "0 0 6px" }}>{user.full_name}</h2>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              <span className="badge progress">{user.role}</span>
              {user.matricule && <span className="badge neutral">matricule {user.matricule}</span>}
            </div>
            <p className="muted" style={{ margin: "8px 0 0" }}>
              {user.email}
              {user.phone && <> · {user.phone}</>}
            </p>
          </div>
        </div>

        {editing && (
          <EditProfile
            initial={{ full_name: user.full_name, phone: user.phone ?? "" }}
            hasPhoto={user.has_photo}
            onDone={async () => {
              await refresh();
              setPhotoVersion((v) => v + 1);
              setEditing(false);
            }}
            onPhotoChanged={async () => {
              await refresh();
              setPhotoVersion((v) => v + 1);
            }}
            onCancel={() => setEditing(false)}
          />
        )}
      </div>

      {/* Personal repair stats only make sense for technicians — admins manage, they don't repair. */}
      {!isAdmin && <TechnicianStats />}
    </div>
  );
}

function EditProfile({
  initial,
  hasPhoto,
  onDone,
  onPhotoChanged,
  onCancel,
}: {
  initial: { full_name: string; phone: string };
  hasPhoto: boolean;
  onDone: () => void;
  onPhotoChanged: () => void;
  onCancel: () => void;
}) {
  const [fullName, setFullName] = useState(initial.full_name);
  const [phone, setPhone] = useState(initial.phone);
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const save = async () => {
    setBusy(true);
    setError("");
    try {
      const body: Record<string, unknown> = { full_name: fullName, phone };
      if (password) {
        if (password.length < 6) throw new Error("Password must be at least 6 characters");
        body.password = password;
      }
      await api.patch("/api/profile/me", body);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Save failed");
    } finally {
      setBusy(false);
    }
  };

  const uploadPhoto = async (file: File) => {
    setError("");
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/profile/me/photo", {
        method: "PUT",
        headers: { Authorization: `Bearer ${getToken() ?? ""}` },
        body: fd,
      });
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(typeof d.detail === "string" ? d.detail : "Upload failed");
      }
      onPhotoChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    }
  };

  const removePhoto = async () => {
    setError("");
    try {
      await api.delete("/api/profile/me/photo");
      onPhotoChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Remove failed");
    }
  };

  return (
    <div style={{ borderTop: "1px solid var(--border)", marginTop: 16, paddingTop: 16 }}>
      <h3>Edit profile</h3>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(200px, 1fr))", gap: 8 }}>
        <div className="field">
          <label>Full name</label>
          <input value={fullName} onChange={(e) => setFullName(e.target.value)} />
        </div>
        <div className="field">
          <label>Phone</label>
          <input value={phone} onChange={(e) => setPhone(e.target.value)} placeholder="e.g. +212 6 12 34 56 78" />
        </div>
        <div className="field">
          <label>New password (optional)</label>
          <input type="text" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="leave blank to keep" />
        </div>
      </div>

      <div style={{ display: "flex", gap: 8, alignItems: "center", marginTop: 12, flexWrap: "wrap" }}>
        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          style={{ display: "none" }}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) uploadPhoto(f);
            e.target.value = "";
          }}
        />
        <button className="secondary" onClick={() => fileRef.current?.click()}>📷 {hasPhoto ? "Change photo" : "Upload photo"}</button>
        {hasPhoto && <button className="secondary" onClick={removePhoto}>Remove photo</button>}
        <span className="muted">JPEG/PNG/WebP, under 2 MB</span>
      </div>

      {error && <div className="error">{error}</div>}
      <div style={{ display: "flex", gap: 8, marginTop: 14 }}>
        <button onClick={save} disabled={busy || !fullName.trim()}>{busy ? "Saving…" : "Save changes"}</button>
        <button className="secondary" onClick={onCancel}>Close</button>
      </div>
    </div>
  );
}

function TechnicianStats() {
  const [stats, setStats] = useState<ProfileStats | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.get<ProfileStats>("/api/profile/stats").then(setStats).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="error">{error}</div>;
  if (!stats) return <p className="muted">Loading…</p>;

  return (
    <>
      <div className="stat-grid">
        <div className="stat">
          <div className="label">Interventions recorded</div>
          <div className="value">{stats.total_interventions}</div>
        </div>
        <div className="stat">
          <div className="label">Personal MTTR</div>
          <div className="value">{formatDuration(stats.mttr_seconds)}</div>
          <div className="sub">average repair time</div>
        </div>
        <div className="stat">
          <div className="label">Downtime handled</div>
          <div className="value">{formatHours(stats.total_downtime_seconds)}</div>
        </div>
      </div>

      <div className="card">
        <h3>Recent interventions</h3>
        {stats.recent.length === 0 ? (
          <p className="muted">No interventions yet.</p>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Stop time</th>
                  <th>Equipment</th>
                  <th>Line</th>
                  <th>Failure</th>
                  <th>Repair time</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {stats.recent.map((iv) => (
                  <tr key={iv.id}>
                    <td className="num">{formatLocal(iv.stop_time)}</td>
                    <td>{iv.equipment_name}</td>
                    <td>{iv.line_name}</td>
                    <td>{iv.failure_type}</td>
                    <td className="num">{formatDuration(iv.repair_time_seconds)}</td>
                    <td>
                      <span className={`badge ${iv.status === "finished" ? "ok" : "progress"}`}>{iv.status}</span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </>
  );
}
