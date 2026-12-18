import { FormEvent, ReactNode, useState } from "react";
import { api, setToken } from "./api";
import type { User } from "./types";

type Mode = "signin" | "activate" | "forgot";

export function AuthScreens({ onSignedIn }: { onSignedIn: (u: User) => void }) {
  const [mode, setMode] = useState<Mode>("signin");
  return (
    <div className="auth-shell">
      <section className="auth-art" aria-hidden="true" />
      <main className="auth-panel">
        <div className="auth-top">EpiLoad academic simulation</div>
        <div className="auth-body">
          <div className="auth-logo">
            <img src="/brand/logo-full.png" alt="EpiLoad" width={150} height={113} />
            <div className="auth-tag">AI-Powered Hospital Outbreak Management</div>
          </div>
          {mode === "signin" && <SignIn onSignedIn={onSignedIn} go={setMode} />}
          {mode === "activate" && <Activate go={setMode} />}
          {mode === "forgot" && <Forgot go={setMode} />}
        </div>
        <div className="auth-foot">© {new Date().getFullYear()} EpiLoad · Privacy &amp; security</div>
      </main>
    </div>
  );
}

function SignIn({ onSignedIn, go }: { onSignedIn: (u: User) => void; go: (m: Mode) => void }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr(""); setBusy(true);
    try { const r = await api<{ token: string; user: User }>("/auth/login", "POST", { username, password }); setToken(r.token); onSignedIn(r.user); }
    catch (ex: any) { setErr(ex.message); } finally { setBusy(false); }
  };
  return (
    <form onSubmit={submit} className="auth-form">
      <h1>Welcome back</h1>
      <p className="auth-sub">Sign in with your assigned demonstration credentials. Do not enter real hospital credentials.</p>
      <AuthField label="Employee email / staff ID">
        <input autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} />
      </AuthField>
      <AuthField label="Password">
        <input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
      </AuthField>
      <div className="auth-right"><button type="button" className="link" onClick={() => go("forgot")}>Forgot Password?</button></div>
      {err && <div className="error-box" role="alert">{err}</div>}
      <button className="primary wide" disabled={busy}>{busy ? "Signing in…" : "Sign In →"}</button>
      <div className="auth-secure"><Shield /> Synthetic demonstration · Authorised evaluators only</div>
      <div className="auth-switch">New to EpiLoad? <button type="button" className="link" onClick={() => go("activate")}>Create / activate staff account</button></div>
    </form>
  );
}

function Activate({ go }: { go: (m: Mode) => void }) {
  const [f, setF] = useState({ employee_no: "", email: "", password: "", password2: "" });
  const [err, setErr] = useState("");
  const [done, setDone] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    if (f.password !== f.password2) return setErr("The passwords do not match");
    setBusy(true);
    try { const r = await api<{ message: string }>("/auth/activate", "POST", { employee_no: f.employee_no.trim(), email: f.email.trim(), password: f.password }); setDone(r.message); }
    catch (ex: any) { setErr(ex.message); } finally { setBusy(false); }
  };
  if (done) return (
    <div className="auth-form">
      <h1>Request sent</h1>
      <div className="callout">{done}</div>
      <button className="primary wide" onClick={() => go("signin")}>Back to sign in</button>
    </div>
  );
  return (
    <form onSubmit={submit} className="auth-form">
      <h1>Activate your account</h1>
      <p className="auth-sub">Use the staff ID and work e-mail on your hospital record. Your manager approves new accounts before first sign-in.</p>
      <AuthField label="Staff ID"><input required autoComplete="off" value={f.employee_no} onChange={(e) => setF({ ...f, employee_no: e.target.value })} /></AuthField>
      <AuthField label="Work e-mail"><input type="email" required autoComplete="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></AuthField>
      <AuthField label="Create password" hint="At least 10 characters with upper- and lower-case letters and a digit">
        <input type="password" required autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
      </AuthField>
      <AuthField label="Repeat password"><input type="password" required autoComplete="new-password" value={f.password2} onChange={(e) => setF({ ...f, password2: e.target.value })} /></AuthField>
      {err && <div className="error-box" role="alert">{err}</div>}
      <button className="primary wide" disabled={busy}>{busy ? "Sending…" : "Request access →"}</button>
      <div className="auth-switch">Already have an account? <button type="button" className="link" onClick={() => go("signin")}>Sign in</button></div>
    </form>
  );
}

function Forgot({ go }: { go: (m: Mode) => void }) {
  const [identifier, setId] = useState("");
  const [done, setDone] = useState("");
  const [err, setErr] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    try { setDone((await api<{ message: string }>("/auth/forgot", "POST", { identifier: identifier.trim() })).message); }
    catch (ex: any) { setErr(ex.message); }
  };
  return (
    <form onSubmit={submit} className="auth-form">
      <h1>Reset password</h1>
      <p className="auth-sub">Enter your work e-mail or staff ID. Your hospital manager will issue a temporary password that you change at next sign-in.</p>
      {done ? <div className="callout">{done}</div> : (
        <>
          <AuthField label="Employee email / staff ID"><input required value={identifier} onChange={(e) => setId(e.target.value)} /></AuthField>
          {err && <div className="error-box" role="alert">{err}</div>}
          <button className="primary wide">Send reset request →</button>
        </>
      )}
      <div className="auth-switch"><button type="button" className="link" onClick={() => go("signin")}>← Back to sign in</button></div>
    </form>
  );
}

const AuthField = ({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) => (
  <label className="auth-field"><span>{label}</span>{children}{hint && <small>{hint}</small>}</label>
);
const Shield = () => (
  <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
    <path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6l7-3z" /><path d="M9 12l2 2 4-4" />
  </svg>
);
