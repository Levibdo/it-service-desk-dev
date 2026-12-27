import { Tickets } from "./Tickets";
import { useEffect, useState, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import { HashRouter, NavLink, Navigate, Route, Routes } from "react-router-dom";
import { api, ApiError, roles, type Account, type Credentials, type Session } from "./api";
import { Users } from "./Users";

import "./style.css";

function App() {
  const [session, setSession] = useState<Session | null>(null);
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);

  function logout(message = "") {
    setSession(null);
    setNotice(message);
  }

  useEffect(() => {
    if (!session) return;
    const expired = () => logout("Sessão expirada ou revogada. Entre novamente.");
    const timer = window.setTimeout(expired, Math.max(0, session.expires - Date.now()));
    let current = true;
    const refresh = async () => {
      try {
        await api<Account>("auth/me", session.token);
      } catch (error) {
        if (current && error instanceof ApiError && error.status === 401) expired();
      }
    };
    window.addEventListener("focus", refresh);
    const poll = window.setInterval(refresh, 60000);
    return () => {
      current = false;
      clearTimeout(timer);
      clearInterval(poll);
      window.removeEventListener("focus", refresh);
    };
  }, [session]);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = Object.fromEntries(new FormData(form));
    form.reset();
    setBusy(true);
    setNotice("");
    const start = Date.now();
    try {
      const result = await api<Credentials>("auth/login", undefined, "POST", data);
      const user = await api<Account>("auth/me", result.access_token);
      setSession({ user, token: result.access_token, expires: start + result.expires_in * 1000 });
    } catch (error) {
      setNotice(error instanceof ApiError ? error.message : "Não foi possível entrar.");
    } finally {
      setBusy(false);
    }
  }

  return <main className={session ? "workspace" : ""}>
    <header><span className="mark" aria-hidden="true">SD</span> SUPORTE INTERNO</header>
    <h1>Service Desk de TI</h1>
    {notice && <p role="alert">{notice}</p>}
    {!session ? <Routes>
      <Route path="/login" element={<section>
        <h2>Acesse sua conta</h2>
        <form onSubmit={login} autoComplete="off">
          <label>Login<input name="username" required autoCapitalize="none" /></label>
          <label>Senha<input name="password" type="password" required autoComplete="off" /></label>
          <button disabled={busy}>{busy ? "Entrando…" : "Entrar"}</button>
        </form>
      </section>} />
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes> : <>
      <nav>
        <strong>{session.user.name} · {roles[session.user.role]}</strong>
        <NavLink to="/">Painel</NavLink>
        <NavLink to="/chamados">Chamados</NavLink>
        {session.user.role === "admin" && <NavLink to="/usuarios">Usuários</NavLink>}
        <button className="secondary" onClick={() => logout()}>Sair</button>
      </nav>
      <Routes>
        <Route path="/" element={<Tickets key="dashboard" dashboard session={session} logout={logout} />} />
        <Route path="/chamados" element={<Tickets session={session} logout={logout} />} />
        <Route path="/usuarios" element={session.user.role === "admin"
          ? <Users session={session} logout={logout} />
          : <p role="alert">Você não tem permissão para acessar esta área.</p>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>}
  </main>;
}

createRoot(document.getElementById("root")!).render(<HashRouter><App /></HashRouter>);
