// Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
// Development period: 1 July 2026 - 21 August 2026

import { useState } from "react";
import { useAuth } from "../auth";
import { Button, Logo, Modal, TextInput } from "../ui";

export default function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [forgotOpen, setForgotOpen] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="login-split">
      <section className="login-hero">
        <div className="login-wordmark">
          <Logo size={20} />
        </div>

        <h1 className="login-headline">
          A calmer shift,
          <br />
          all in <em>one place</em>.
        </h1>
      </section>

      <section className="login-panel">
        <div className="login-form-box">
          <h2 style={{ fontSize: 22 }}>Sign in</h2>

          <form className="login-form" onSubmit={submit}>
            <TextInput
              type="email"
              label="Email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoFocus
            />
            <TextInput
              type="password"
              label="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
            {error && <div className="error">{error}</div>}
            <Button type="submit" variant="primary" block disabled={busy}>
              {busy ? "Signing in…" : "Sign in"}
            </Button>
          </form>

          <button type="button" className="link-button" onClick={() => setForgotOpen(true)}>
            Forgot password?
          </button>
        </div>
      </section>

      {forgotOpen && <ForgotPassword initialEmail={email} onClose={() => setForgotOpen(false)} />}
    </div>
  );
}

/**
 * Self-service password reset, in two steps inside one dialog.
 *
 * Step 1 only advances once the server confirms the address has an account and
 * the code actually went out. An unknown address, a deactivated account or a
 * transport failure all stop here with the reason — otherwise somebody who
 * mistyped their address sits on step 2 waiting for a code that is never
 * coming, and calls the admin anyway.
 */
function ForgotPassword({ initialEmail, onClose }: { initialEmail: string; onClose: () => void }) {
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState(initialEmail);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [minutes, setMinutes] = useState(15);
  const [sentTo, setSentTo] = useState("");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);
  const [busy, setBusy] = useState(false);

  const request = async (e: React.FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/auth/forgot-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail ?? "Could not send the code");
      if (typeof data.expires_in_minutes === "number") setMinutes(data.expires_in_minutes);
      if (typeof data.detail === "string") setSentTo(data.detail);
      setStep("code");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not send the code");
    } finally {
      setBusy(false);
    }
  };

  const reset = async (e: React.FormEvent) => {
    e.preventDefault();
    if (password !== confirm) {
      setError("The two passwords do not match");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const res = await fetch("/api/auth/reset-password", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, code: code.trim(), new_password: password }),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(typeof data.detail === "string" ? data.detail : "Invalid or expired code");
      }
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset the password");
    } finally {
      setBusy(false);
    }
  };

  if (done) {
    return (
      <Modal maxWidth={420} title="Password changed" onClose={onClose}>
        <p className="muted">You can now sign in with your new password.</p>
        <div className="modal-actions">
          <Button variant="primary" block onClick={onClose}>
            Back to sign in
          </Button>
        </div>
      </Modal>
    );
  }

  return (
    <Modal
      maxWidth={420}
      title="Reset your password"
      subtitle={
        step === "email"
          ? "We'll email you a code."
          : `Enter the 8-digit code sent to ${email}. It expires in ${minutes} minutes.`
      }
      onClose={onClose}
    >
      {step === "email" ? (
        <form className="stack" onSubmit={request}>
          <TextInput
            type="email"
            label="Your email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
            autoFocus
          />
          {error && <div className="error">{error}</div>}
          <Button type="submit" variant="primary" block disabled={busy || !email}>
            {busy ? "Sending…" : "Send code"}
          </Button>
        </form>
      ) : (
        <form className="stack" onSubmit={reset}>
          {sentTo && <p className="note brand">{sentTo}</p>}
          <TextInput
            label="8-digit code"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={8}
            required
            autoFocus
          />
          <TextInput
            type="password"
            label="New password (min 6 characters)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={6}
            required
          />
          <TextInput
            type="password"
            label="Confirm new password"
            value={confirm}
            onChange={(e) => setConfirm(e.target.value)}
            minLength={6}
            required
          />
          {error && <div className="error">{error}</div>}
          <Button type="submit" variant="primary" block disabled={busy || code.length < 4 || password.length < 6}>
            {busy ? "Saving…" : "Set new password"}
          </Button>
          <button type="button" className="link-button" onClick={() => { setStep("email"); setError(""); }}>
            Use a different email
          </button>
        </form>
      )}
    </Modal>
  );
}
