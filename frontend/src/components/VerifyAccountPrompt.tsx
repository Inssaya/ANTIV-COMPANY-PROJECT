// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { useAuth } from "../auth";
import { Button, Modal, TextInput } from "../ui";

interface CodeSentOut {
  sent: boolean;
  expires_in_minutes: number;
  detail: string;
}

/**
 * Nudges an unverified account to verify, once per login.
 *
 * Verification is never a login gate (an admin already set the password), so
 * this only ever nags — it opens once when the console mounts and stays
 * closed once dismissed, even if the account is still unverified on the next
 * page. It reopens on the next fresh login because that state does not
 * survive a remount.
 */
export default function VerifyAccountPrompt() {
  const { user, refresh } = useAuth();
  const [dismissed, setDismissed] = useState(false);
  const [step, setStep] = useState<"prompt" | "code" | "change-email">("prompt");
  const [code, setCode] = useState("");
  const [newEmail, setNewEmail] = useState("");
  const [minutes, setMinutes] = useState(15);
  const [sentTo, setSentTo] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  // A verification landing mid-session (change-email, or a fresh /me refresh)
  // should not reopen something the user already dismissed this login.
  useEffect(() => {
    if (user?.is_verified) setDismissed(true);
  }, [user?.is_verified]);

  if (!user || user.is_verified || dismissed) return null;

  const close = () => setDismissed(true);

  const sendCode = async () => {
    setBusy(true);
    setError("");
    try {
      const res = await api.post<CodeSentOut>("/api/auth/request-verification");
      if (!res.sent) {
        setError(res.detail || "Could not send the code");
        return;
      }
      setMinutes(res.expires_in_minutes);
      setSentTo(res.detail);
      setStep("code");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send the code");
    } finally {
      setBusy(false);
    }
  };

  const submitCode = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api.post("/api/auth/verify-email", { code: code.trim() });
      await refresh();
      setDismissed(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Invalid or expired code");
    } finally {
      setBusy(false);
    }
  };

  const submitNewEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await api.post<CodeSentOut>("/api/auth/change-email", { new_email: newEmail.trim() });
      await refresh();
      if (!res.sent) {
        setError(res.detail || "Email updated, but the code could not be sent");
        setStep("prompt");
        return;
      }
      setMinutes(res.expires_in_minutes);
      setSentTo(res.detail);
      setCode("");
      setStep("code");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not change the email");
    } finally {
      setBusy(false);
    }
  };

  if (step === "change-email") {
    return (
      <Modal title="Change your email" subtitle="We'll send the code to the new address instead." onClose={close}>
        <form className="stack" onSubmit={submitNewEmail}>
          <TextInput
            type="email"
            label="New email"
            value={newEmail}
            onChange={(e) => setNewEmail(e.target.value)}
            required
            autoFocus
          />
          {error && <div className="error">{error}</div>}
          <Button type="submit" variant="primary" block disabled={busy || !newEmail}>
            {busy ? "Sending…" : "Send code to this address"}
          </Button>
          <button type="button" className="link-button" onClick={() => { setStep("prompt"); setError(""); }}>
            Cancel
          </button>
        </form>
      </Modal>
    );
  }

  if (step === "code") {
    return (
      <Modal
        title="Enter the code"
        subtitle={`${sentTo || `Sent to ${user.email}.`} It expires in ${minutes} minutes.`}
        onClose={close}
      >
        <form className="stack" onSubmit={submitCode}>
          <TextInput
            label="Verification code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={8}
            required
            autoFocus
          />
          {error && <div className="error">{error}</div>}
          <Button type="submit" variant="primary" block disabled={busy || code.length < 4}>
            {busy ? "Verifying…" : "Verify"}
          </Button>
          <div className="modal-actions" style={{ justifyContent: "center", gap: "var(--space-4)" }}>
            <button type="button" className="link-button" disabled={busy} onClick={sendCode}>
              Send code again
            </button>
            <button type="button" className="link-button" onClick={() => { setStep("change-email"); setError(""); }}>
              Change email
            </button>
          </div>
        </form>
      </Modal>
    );
  }

  return (
    <Modal title="Verify your email" subtitle="Confirms we can reach you — not required to use the app." onClose={close}>
      <div className="stack">
        <p className="muted">
          A code will be sent to <strong>{user.email}</strong>. You can keep using the platform without
          verifying, but a verified address is how a lost password gets recovered.
        </p>
        {error && <div className="error">{error}</div>}
        <Button variant="primary" block disabled={busy} onClick={sendCode}>
          {busy ? "Sending…" : "Send verification code"}
        </Button>
        <div className="modal-actions" style={{ justifyContent: "center", gap: "var(--space-4)" }}>
          <button type="button" className="link-button" onClick={() => { setStep("change-email"); setError(""); }}>
            Use a different email
          </button>
          <button type="button" className="link-button" onClick={close}>
            Not now
          </button>
        </div>
      </div>
    </Modal>
  );
}
