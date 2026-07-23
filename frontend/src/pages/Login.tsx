import { useState } from "react";
import { useAuth } from "../auth";
import { Button, Icon, TextInput } from "../ui";

/**
 * Access screen: split canvas. Left — the brand field: wordmark, headline and a
 * mono status readout over the blueprint grid. Right — the access panel.
 */
export default function Login() {
  const { login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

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
          <span className="mark" aria-hidden>
            <Icon name="wrench" size={18} />
          </span>
          ANTIV
        </div>

        <h1 className="login-headline">
          The plant,
          <br />
          under <em>control</em>.
        </h1>

        <div className="login-meta" aria-hidden>
          <span><span className="on">●</span> maintenance console</span>
          <span>interventions · kpi · failure risk · ai reports</span>
        </div>
      </section>

      <section className="login-panel">
        <div className="login-form-box">
          <div className="stack-sm">
            <span className="kicker">Access</span>
            <h2 style={{ fontSize: 22 }}>Sign in to the console</h2>
            <p className="muted">Use the account your administrator gave you.</p>
          </div>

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
              {busy ? "Signing in…" : "Enter the console"}
            </Button>
          </form>
        </div>
      </section>
    </div>
  );
}
