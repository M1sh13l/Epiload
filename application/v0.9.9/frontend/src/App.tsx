import { createContext, FormEvent, ReactNode, useContext, useEffect, useState } from "react";
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { api, hasToken, onSessionExpired, setToken, trackHumanActivity } from "./api";
import type { Network, User } from "./types";
import { ErrorBox, Loading, title, useApi, useUi } from "./ui";
import Overview from "./pages/Overview";
import Patients from "./pages/Patients";
import PatientDetail from "./pages/PatientDetail";
import Transfers from "./pages/Transfers";
import BedBoard from "./pages/BedBoard";
import Forecasts from "./pages/Forecasts";
import Alerts from "./pages/Alerts";
import Resources from "./pages/Resources";
import Admin from "./pages/Admin";
import Audit from "./pages/Audit";
import ModelInfo from "./pages/ModelInfo";
import ShiftBoard from "./pages/ShiftBoard";
import MySchedule from "./pages/MySchedule";
import StaffSchedules from "./pages/StaffSchedules";
import { AuthScreens } from "./auth";
import Outpatients from "./pages/Outpatients";
import Assignments from "./pages/Assignments";
import Nursing from "./pages/Nursing";
import PhysicianHome from "./pages/PhysicianHome";
import PhysicianPatients from "./pages/PhysicianPatients";
import PhysicianRota from "./pages/PhysicianRota";
import { ProfileView } from "./pages/MySchedule";

const AuthCtx = createContext<{ user: User; network: Network | null; refreshNetwork: () => void; signOut: () => void }>(null!);
export const useAuth = () => useContext(AuthCtx);

const POS_LABEL: Record<string, string> = { staff_nurse: "Staff nurse", charge_nurse: "Charge nurse", head_nurse: "Head nurse", director_of_nursing: "Director of nursing",
  resident: "Resident", specialist: "Specialist", consultant: "Consultant" };
export const ROLE_LABEL: Record<string, string> = {
  nurse: "Nurse", clinician: "Physician", manager: "Hospital manager", coordinator: "Transfer coordinator",
  bed_manager: "Bed manager", resource_officer: "Resource officer", dispatcher: "Ambulance dispatcher", transport: "Transport medical team",
  regional: "Regional coordinator", admin: "System administrator",
};

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(hasToken());
  useEffect(() => {
    onSessionExpired(() => setUser(null));
    const events = ["pointerdown", "keydown", "touchstart", "wheel"];
    events.forEach(e => window.addEventListener(e, trackHumanActivity, { passive: true }));
    if (hasToken()) api<User>("/auth/me").then(setUser).catch(() => setToken(null)).finally(() => setChecking(false));
    return () => events.forEach(e => window.removeEventListener(e, trackHumanActivity));
  }, []);
  if (checking) return <div className="center-page"><Loading what="Restoring session" /></div>;
  if (!user) return <AuthScreens onSignedIn={setUser} />;
  if (user.must_change_password) return <ChangePassword user={user} onDone={setUser} />;
  return <BrowserRouter><Shell user={user} onSignOut={() => setUser(null)} /></BrowserRouter>;
}

type Item = [string, string, string];
function nav(u: User): Item[] {
  const home: Item = ["/", "◫", "Home"];
  switch (u.role) {
    case "nurse":
      if (u.position === "director_of_nursing") return [["/", "◫", "Nursing"], ["/ward", "▦", "Inpatients"], ["/assignments", "⇆", "Assignments"], ["/patients", "☰", "All patients"]];
      if (u.position === "head_nurse") return [["/", "◫", "Nursing"], ["/ward", "▦", "Inpatients"], ["/assignments", "⇆", "Assignments"], ["/patients", "☰", "All patients"]];
      return [["/", "▦", "My shift"], ["/patients", "☰", "All patients"], ["/outpatients", "◷", "Outpatients"],
        ["/assignments", "⇆", u.position === "charge_nurse" ? "Assignments" : "Unit assignments"], ["/transfers", "⇄", "Transfer tasks"], ["/schedule", "▤", "My schedule"]];
    case "clinician": return [["/", "◫", "Worklist"], ["/ward", "▦", "My patients"], ["/patients", "☰", "All patients"], ["/outpatients", "◷", "Clinic"],
      ["/schedule", "▤", "My rota"], ["/transfers", "⇄", "Transfers"]];
    case "coordinator": return [["/", "⇄", "Transfer center"], ["/patients", "＋", "Patients"], ["/beds", "▥", "Beds"], ["/overview", "◫", "Hospital overview"]];
    case "bed_manager": return [["/", "▥", "Bed board"], ["/transfers", "⇄", "Transfers"]];
    case "resource_officer": return [["/", "⇄", "Transfer tasks"], ["/beds", "▥", "Bed board"]];
    case "dispatcher": return [["/", "⇄", "Dispatch"]];
    case "transport": return [["/", "⇄", "My transports"]];
    case "manager": return [home, ["/transfers", "⇄", "Transfers"], ["/beds", "▥", "Beds"], ["/staff", "☷", "Staff"], ["/forecasts", "⌁", "Capacity forecast"], ["/resources", "▤", "Resources"], ["/alerts", "◔", "Alerts"], ["/audit", "≡", "Audit log"]];
    case "regional": return [["/", "◫", "Network"], ["/transfers", "⇄", "Transfers"], ["/forecasts", "⌁", "Forecasts"], ["/alerts", "◔", "Alerts"], ["/audit", "≡", "Audit log"]];
    default: return [["/", "◫", "Network"], ["/admin", "⚙", "Administration"], ["/resources", "▤", "Resources"], ["/forecasts", "⌁", "Forecasts"], ["/alerts", "◔", "Alerts"], ["/audit", "≡", "Audit log"], ["/models", "ⓘ", "Models"]];
  }
}

// A single client route contract is used by both navigation and direct URL entry.
// The API remains authoritative for data and mutation authorization.
const PAGE_PERM: Record<string, string[]> = {
  "/patients": ["patient.list"], "/patients/:id": ["patient.record"], "/transfers": ["transfer.view"],
  "/beds": ["beds.board"], "/outpatients": ["outpatient.view"], "/assignments": ["assignments.view"],
  "/ward": ["ward.board"], "/nursing": ["nursing.overview"], "/staff": ["staff.manage.hospital", "resources.manage"],
  "/audit": ["audit.read"], "/admin": ["admin.users"], "/models": ["admin.system"], "/resources": ["resources.manage"],
};
const PAGE_ROLE: Record<string, string[]> = {
  "/overview": ["manager", "coordinator", "regional", "admin"],
  "/forecasts": ["manager", "regional", "admin"], "/alerts": ["manager", "regional", "admin"],
  "/schedule": ["nurse", "clinician"], "/nursing": ["nurse"], "/staff": ["manager"],
};
const PAGE_TITLE: Record<string,string> = {"/profile":"My profile", "/schedule":"My schedule", "/nursing":"Nursing", "/ward":"Inpatients", "/patients/:id":"Patient record", "/overview":"Hospital overview", "/forecasts":"Capacity forecast", "/alerts":"Alerts", "/resources":"Resources", "/audit":"Audit log", "/admin":"Administration", "/models":"Models", "/patients":"Patients", "/staff":"Staff", "/transfers":"Transfers", "/beds":"Beds", "/assignments":"Assignments", "/outpatients":"Outpatients"};
export function routeAllowed(u: User, path: string) {
  if (path === "/" || path === "/profile") return true;
  if (!(path in PAGE_PERM) && !(path in PAGE_ROLE)) return false;
  if (PAGE_ROLE[path] && !PAGE_ROLE[path].includes(u.role)) return false;
  if (path === "/schedule") return Boolean(u.staff_id) && can(u, u.role === "clinician" ? "schedule.physicians" : "schedule.request");
  return !PAGE_PERM[path] || can(u, ...PAGE_PERM[path]);
}
function RouteGate({ path, children }: { path: string; children: ReactNode }) {
  const { user } = useAuth();
  return routeAllowed(user, path) ? <>{children}</> : <div className="card" role="status"><h2>Not available for your role</h2><p className="muted">Your account does not have access to this page.</p></div>;
}

function homeFor(u: User) {
  if (u.role === "nurse") return u.position === "head_nurse" || u.position === "director_of_nursing" ? <Nursing /> : <ShiftBoard />;
  if (u.role === "clinician") return <PhysicianHome />;
  if (u.role === "bed_manager") return <BedBoard />;
  if (["coordinator", "resource_officer", "dispatcher", "transport"].includes(u.role)) return <Transfers />;
  return <Overview />;
}

function Shell({ user, onSignOut }: { user: User; onSignOut: () => void }) {
  const { data: network, error: networkError, reload } = useApi<Network>("/network", [], 30000);
  const loc = useLocation();
  const [menu, setMenu] = useState(false);
  useEffect(() => setMenu(false), [loc.pathname]);
  const signOut = async () => { try { await api("/auth/logout", "POST"); } catch { /* ignore */ } setToken(null); onSignOut(); };
  const own = network?.hospitals.find((h) => h.id === user.hospital_id);
  const openAlerts = network ? (user.hospital_id ? own?.alerts?.length ?? 0 : network.hospitals.reduce((a, h) => a + (h.alerts?.length || 0), 0)) : 0;
  const items = nav(user).filter(([to]) => routeAllowed(user, to));
  const routeKey = /^\/patients\/[^/]+\/?$/.test(loc.pathname) ? "/patients/:id" : loc.pathname.replace(/\/$/, "") || "/";
  const page = !routeAllowed(user, routeKey) ? "Access restricted" : items.find(([p]) => p === routeKey)?.[2] || PAGE_TITLE[routeKey] || "Page not found";
  return (
    <AuthCtx.Provider value={{ user, network, refreshNetwork: reload, signOut }}>
      <div className={`shell ${menu ? "menu-open" : ""}`}>
        <aside className="sidebar">
          <div className="brand"><img src="/brand/logo-icon.png" alt="" width={34} height={34} /><span>Epi<span className="accent">Load</span></span></div>
          <button className="menu-toggle" aria-label="Menu" aria-expanded={menu} aria-controls="workspace-navigation" onClick={() => setMenu(!menu)}>☰</button>
          <ProfileCard user={user} />
          <nav id="workspace-navigation" aria-label="Workspace navigation">
            {items.map(([to, icon, label]) => (
              <NavLink key={to} to={to} end={to === "/"} className={({ isActive }) => (isActive ? "active" : "")}>
                <span className="nav-icon">{icon}</span>{label}
                {to === "/alerts" && openAlerts > 0 && <span className="badge">{openAlerts}</span>}
              </NavLink>
            ))}
          </nav>
          <div className="side-foot">
            <button className="ghost on-dark" onClick={signOut}>Sign out</button>
          </div>
        </aside>
        <main>
          <header className="topbar">
            <div><div className="crumb">{own?.name || (user.role === "admin" ? "Administration" : "Regional network")}</div><h1>{page}</h1></div>
            <div className="account">
              <ThemeToggle />
              <div className="who"><b>{user.display_name}</b><small>{POS_LABEL[user.position || ""] || ROLE_LABEL[user.role]} · {user.username}</small></div>
              <div className="avatar">{user.display_name.split(/[ ·]+/).filter(Boolean).map((x) => x[0]).slice(0, 2).join("")}</div>
            </div>
          </header>
          <div className="callout small" role="note">Academic simulation only · Do not enter real patient or staff information · Not for clinical care.</div>
          {!network ? (networkError ? <ErrorBox msg={networkError} retry={reload} /> : <Loading />) : (
            <Routes>
              <Route path="/" element={homeFor(user)} />
              <Route path="/outpatients" element={<RouteGate path="/outpatients"><RequirePerm perm="outpatient.view"><Outpatients /></RequirePerm></RouteGate>} />
              <Route path="/assignments" element={<RouteGate path="/assignments"><RequirePerm perm="assignments.view"><Assignments /></RequirePerm></RouteGate>} />
              <Route path="/nursing" element={<RouteGate path="/nursing"><RequirePerm perm="nursing.overview"><Nursing /></RequirePerm></RouteGate>} />
              <Route path="/ward" element={<RouteGate path="/ward"><RequirePerm perm="ward.board">{user.role === "clinician" ? <PhysicianPatients /> : <ShiftBoard />}</RequirePerm></RouteGate>} />
              <Route path="/patients" element={<RouteGate path="/patients"><RequirePerm perm="patient.list"><Patients /></RequirePerm></RouteGate>} />
              <Route path="/profile" element={user.staff_id ? <ProfileView /> : <AccountView user={user} />} />
              <Route path="/schedule" element={<RouteGate path="/schedule"><RequirePerm perm={["schedule.request", "schedule.physicians"]}>{user.role === "clinician" ? <PhysicianRota /> : <MySchedule />}</RequirePerm></RouteGate>} />
              <Route path="/staff" element={<RouteGate path="/staff"><RequirePerm perm={["staff.manage.hospital", "resources.manage"]}><StaffSchedules /></RequirePerm></RouteGate>} />
              <Route path="/patients/:id" element={<RouteGate path="/patients/:id"><RequirePerm perm="patient.record"><PatientDetail /></RequirePerm></RouteGate>} />
              <Route path="/transfers" element={<RouteGate path="/transfers"><RequirePerm perm="transfer.view"><Transfers /></RequirePerm></RouteGate>} />
              <Route path="/beds" element={<RouteGate path="/beds"><RequirePerm perm="beds.board"><BedBoard /></RequirePerm></RouteGate>} />
              <Route path="/overview" element={<RouteGate path="/overview"><Overview /></RouteGate>} />
              <Route path="/forecasts" element={<RouteGate path="/forecasts"><Forecasts /></RouteGate>} />
              <Route path="/alerts" element={<RouteGate path="/alerts"><Alerts /></RouteGate>} />
              <Route path="/resources" element={<RouteGate path="/resources"><Resources /></RouteGate>} />
              <Route path="/audit" element={<RouteGate path="/audit"><Audit /></RouteGate>} />
              <Route path="/admin" element={<RouteGate path="/admin"><Admin /></RouteGate>} />
              <Route path="/models" element={<RouteGate path="/models"><RequirePerm perm="admin.system"><ModelInfo /></RequirePerm></RouteGate>} />
              <Route path="*" element={<Navigate to="/" />} />
            </Routes>
          )}
          <footer>EpiLoad v0.9.9{network ? ` · ${network.today}` : ""}</footer>
        </main>
      </div>
    </AuthCtx.Provider>
  );
}

function ChangePassword({ user, onDone }: { user: User; onDone: (u: User) => void }) {
  const [cur, setCur] = useState(""); const [nw, setNw] = useState(""); const [nw2, setNw2] = useState(""); const [err, setErr] = useState("");
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setErr("");
    if (nw !== nw2) return setErr("The new passwords do not match");
    try { await api("/auth/change-password", "POST", { current_password: cur, new_password: nw }); onDone({ ...user, must_change_password: false }); }
    catch (ex: any) { setErr(ex.message); }
  };
  return (
    <div className="center-page">
      <form className="card narrow" onSubmit={submit}>
        <img src="/brand/logo-full.png" alt="EpiLoad" width={120} height={90} className="cp-logo" />
        <h2>Choose a new password</h2>
        <p className="muted">Welcome, {user.display_name}. Set a new password (at least 10 characters, upper- and lower-case letters and a digit).</p>
        <label className="field"><span>Temporary password</span><input type="password" required value={cur} onChange={(e) => setCur(e.target.value)} /></label>
        <label className="field"><span>New password</span><input type="password" required value={nw} onChange={(e) => setNw(e.target.value)} /></label>
        <label className="field"><span>Repeat new password</span><input type="password" required value={nw2} onChange={(e) => setNw2(e.target.value)} /></label>
        <button className="primary wide">Save password</button>
        {err && <div className="error-box">{err}</div>}
      </form>
    </div>
  );
}

function ThemeToggle() {
  const [theme, setTheme] = useState(document.documentElement.dataset.theme || "light");
  const flip = () => {
    const t = theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = t; setTheme(t);
    try { localStorage.setItem("epiload-theme", t); } catch { /* storage unavailable */ }
  };
  return <button className="icon-btn" onClick={flip} title={theme === "dark" ? "Light mode" : "Dark mode"} aria-label="Toggle dark mode">{theme === "dark" ? "☀" : "☾"}</button>;
}

/** The server enforces every permission; the client uses the same list (from /auth/me) to guard pages and hide navigation. */
export function can(u: User, ...perms: string[]) {
  return perms.some((p) => (u.permissions || []).includes(p));
}
export function RequirePerm({ perm, children }: { perm: string | string[]; children: ReactNode }) {
  const { user } = useAuth();
  return can(user, ...(Array.isArray(perm) ? perm : [perm])) ? <>{children}</> : <div className="card"><h2 className="local-heading">Not available for your role</h2><p className="muted">Your account does not have access to this page.</p></div>;
}
export function RequireRole({ roles, children }: { roles: string[]; children: ReactNode }) {
  const { user } = useAuth();
  return roles.includes(user.role) ? <>{children}</> : <div className="card"><h2 className="local-heading">Not available for your role</h2><p className="muted">{title(user.role)} accounts cannot open this page.</p></div>;
}
export { useUi };

function ProfileCard({ user }: { user: User }) {
  const { data } = useApi<{ job_title: string | null; employee_no: string | null; department: string | null; display_name: string }>(user.staff_id ? "/me/profile" : null, [user.staff_id]);
  const name = data?.display_name || user.display_name;
  const initials = name.replace(/^Dr\.\s*/, "").split(/[ ·]+/).filter(Boolean).map((x) => x[0]).slice(0, 2).join("");
  return (
    <NavLink to="/profile" className={({ isActive }) => `profile-card ${isActive ? "active" : ""}`}>
      <div className="avatar">{initials}</div>
      <div className="pc-text"><b>{name}</b>
        <small>{data?.job_title || ROLE_LABEL[user.role]}</small>
        <small>{data?.employee_no ? `ID ${data.employee_no}` : user.username}{data?.department ? ` · ${data.department === "icu" ? "ICU" : data.department === "general" ? "General ward" : title(data.department)}` : ""}</small></div>
    </NavLink>
  );
}

function AccountView({ user }: { user: User }) {
  return (
    <div className="card narrow">
      <h2 className="h2">{user.display_name}</h2>
      <dl className="kv"><dt>Role</dt><dd>{ROLE_LABEL[user.role]}</dd><dt>Sign-in</dt><dd>{user.username}</dd><dt>Hospital</dt><dd>{user.hospital_id || "Regional / system"}</dd></dl>
      <p className="muted small">This account is not linked to a staff record, so there are no personal details to show.</p>
    </div>
  );
}
