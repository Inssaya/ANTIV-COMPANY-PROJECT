import { useState } from "react";
import { useAuth } from "../auth";
import { Button, Icon, TextInput } from "../ui";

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
            <Icon name="shield" size={18} />
          </span>
          APTIV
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
        </div>
      </section>
    </div>
  );
}
