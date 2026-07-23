import { useEffect, useRef, useState } from "react";
import { api, getToken } from "../api";
import { useAuth } from "../auth";
import AuthImage from "../components/AuthImage";
import type { ProfileStats } from "../types";
import {
  Button,
  Card,
  DataTable,
  EmptyState,
  PageHeader,
  Pill,
  StatCard,
  TextInput,
  type Column,
} from "../ui";
import { formatDuration, formatHours, formatLocal } from "../util";

type RecentRow = ProfileStats["recent"][number];

export default function Profile() {
  const { user, refresh } = useAuth();
  const [editing, setEditing] = useState(false);
  // Cache-buster so a freshly uploaded photo is re-fetched.
  const [photoVersion, setPhotoVersion] = useState(0);

  if (!user) return null;
  const isAdmin = user.role === "admin";
  const initials = user.full_name.split(/\s+/).slice(0, 2).map((s) => s[0]?.toUpperCase()).join("");

  return (
    <>
      <PageHeader
        subtitle="Your account details"
        actions={!editing && <Button onClick={() => setEditing(true)}>Edit profile</Button>}
      />

      {/* Flat surface + a brand avatar ring — the decorative gradient banner is gone. */}
      <Card>
        <div className="stack">
          <div className="profile-head">
            <div className="avatar lg">
              {user.has_photo ? (
                <AuthImage
                  src={`/api/profile/me/photo?v=${photoVersion}`}
                  alt={user.full_name}
                  fallback={<span>{initials}</span>}
                />
              ) : (
                <span>{initials}</span>
              )}
            </div>
            <div className="profile-identity">
              <div className="profile-name">{user.full_name}</div>
              <div className="profile-pills">
                <Pill tone="brand">{user.role === "admin" ? "Administrator" : "Technician"}</Pill>
                {user.matricule && <Pill tone="neutral">matricule {user.matricule}</Pill>}
                {!user.is_active && <Pill tone="danger">inactive</Pill>}
              </div>
            </div>
          </div>

          <div className="grid grid-tiles">
            <div className="info-tile">
              <div className="k">Email</div>
              <div className="v">{user.email}</div>
            </div>
            <div className="info-tile">
              <div className="k">Phone</div>
              <div className="v">{user.phone || <span className="muted">not set</span>}</div>
            </div>
            <div className="info-tile">
              <div className="k">Member since</div>
              <div className="v">
                {new Date(user.created_at).toLocaleDateString(undefined, {
                  day: "numeric",
                  month: "long",
                  year: "numeric",
                })}
              </div>
            </div>
            <div className="info-tile">
              <div className="k">Role</div>
              <div className="v">
                {user.role === "admin" ? "Administrator — full access" : "Technician — records interventions"}
              </div>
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
      </Card>

      {/* Personal repair stats only make sense for technicians — admins manage,
          they don't repair. Admins get the account/security card instead, so
          neither role is left staring at an empty page. */}
      {isAdmin ? <SecurityCard onEdit={() => setEditing(true)} /> : <TechnicianStats />}
    </>
  );
}

/** Fills the space under an admin's details with something actionable. */
function SecurityCard({ onEdit }: { onEdit: () => void }) {
  return (
    <Card title="Account & security" subtitle="How you sign in to the platform">
      <div className="grid grid-tiles">
        <div className="info-tile">
          <div className="k">Password</div>
          <div className="v">Set — change it from Edit profile</div>
        </div>
        <div className="info-tile">
          <div className="k">Sign-in method</div>
          <div className="v">Email &amp; password</div>
        </div>
        <div className="info-tile">
          <div className="k">Session</div>
          <div className="v">Token stored in this browser</div>
        </div>
        <div className="info-tile">
          <div className="k">Photo</div>
          <div className="v">JPEG/PNG/WebP, under 2 MB</div>
        </div>
      </div>
      <div className="row" style={{ marginTop: "var(--space-4)" }}>
        <Button onClick={onEdit}>Change password</Button>
      </div>
    </Card>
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
    <div className="stack" style={{ borderTop: "1px solid var(--line)", paddingTop: "var(--space-5)" }}>
      <h2>Edit profile</h2>
      <div className="grid grid-tiles">
        <TextInput label="Full name" value={fullName} onChange={(e) => setFullName(e.target.value)} />
        <TextInput
          label="Phone"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          placeholder="e.g. +212 6 12 34 56 78"
        />
        <TextInput
          label="New password (optional)"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          placeholder="leave blank to keep"
        />
      </div>

      <div className="row">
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
        <Button icon="camera" onClick={() => fileRef.current?.click()}>
          {hasPhoto ? "Change photo" : "Upload photo"}
        </Button>
        {hasPhoto && <Button onClick={removePhoto}>Remove photo</Button>}
        <span className="muted">JPEG/PNG/WebP, under 2 MB</span>
      </div>

      {error && <div className="error">{error}</div>}
      <div className="row">
        <Button variant="primary" onClick={save} disabled={busy || !fullName.trim()}>
          {busy ? "Saving…" : "Save changes"}
        </Button>
        <Button onClick={onCancel}>Close</Button>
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

  const columns: Column<RecentRow>[] = [
    { key: "stop", header: "Stop time", align: "right", render: (iv) => formatLocal(iv.stop_time) },
    { key: "equipment", header: "Equipment", render: (iv) => iv.equipment_name },
    { key: "line", header: "Line", render: (iv) => iv.line_name },
    { key: "failure", header: "Failure", render: (iv) => iv.failure_type },
    {
      key: "repair",
      header: "Repair time",
      align: "right",
      render: (iv) => formatDuration(iv.repair_time_seconds),
    },
    {
      key: "status",
      header: "Status",
      render: (iv) => <Pill tone={iv.status === "finished" ? "success" : "warning"}>{iv.status === "finished" ? "finished" : "in progress"}</Pill>,
    },
  ];

  return (
    <>
      <div className="stat-grid cols-3">
        <StatCard label="Interventions recorded" value={stats.total_interventions} caption="all time" />
        <StatCard
          label="Personal MTTR"
          value={formatDuration(stats.mttr_seconds)}
          caption="average repair time"
        />
        <StatCard
          label="Downtime handled"
          value={formatHours(stats.total_downtime_seconds)}
          caption="machine stopped"
        />
      </div>

      <Card title="Recent interventions">
        <DataTable
          columns={columns}
          rows={stats.recent}
          rowKey={(iv) => iv.id}
          empty={<EmptyState title="No interventions yet" hint="Your recorded repairs will appear here." />}
        />
      </Card>
    </>
  );
}
