import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError, roles, type Account, type Session } from "./api";

type Props = { session: Session; logout: (message: string) => void };
type Page = { items: Account[]; total: number };

export function Users({ session, logout }: Props) {
  const [page, setPage] = useState(1);
  const [data, setData] = useState<Page>();
  const [editing, edit] = useState<Account | null>();
  const [revision, reload] = useState(0);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  function failure(error: unknown) {
    if (error instanceof ApiError && error.status === 401) logout(error.message);
    else setMessage(error instanceof ApiError ? error.message : "Erro de comunicação.");
  }

  useEffect(() => {
    let active = true;
    setData(undefined);
    api<Page>("users?page_size=10&page=" + page, session.token)
      .then(result => { if (active) setData(result); })
      .catch(error => { if (active) failure(error); });
    return () => { active = false; };
  }, [page, revision, session.token]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = event.currentTarget;
    const changes: Record<string, unknown> = Object.fromEntries(new FormData(form));
    form.querySelector<HTMLInputElement>("input[type=password]")!.value = "";
    if (editing) {
      if (!changes.password) delete changes.password;
      if (changes.role === editing.role) delete changes.role;
      if (changes.name === editing.name) delete changes.name;
      const active = changes.active === "yes";
      if (active === editing.active) delete changes.active;
      else changes.active = active;
      if (changes.revoke) changes.revoke = true;
    }
    if (!Object.keys(changes).length) return setMessage("Nenhuma alteração informada.");
    setBusy(true);
    setMessage("");
    try {
      await api(editing ? "users/" + editing.id : "users", session.token,
                editing ? "PATCH" : "POST", changes);
      if (editing?.id === session.user.id && Object.keys(changes).some(k => k !== "name")) {
        logout("Conta atualizada. Entre novamente.");
        return;
      }
      setMessage(editing ? "Conta atualizada." : "Conta criada.");
      edit(undefined);
      reload(n => n + 1);
    } catch (error) {
      failure(error);
    } finally {
      setBusy(false);
    }
  }

  return <section>
    <div className="row"><h2>Usuários</h2>
      {editing === undefined && <button onClick={() => { edit(null); setMessage(""); }}>Nova conta</button>}
    </div>
    {message && <p role="status">{message}</p>}
    {editing !== undefined ? <form onSubmit={save} autoComplete="off">
      <h3>{editing ? "Editar " + editing.username : "Nova conta"}</h3>
      <label>Nome de exibição<input name="name" defaultValue={editing?.name} required maxLength={120} /></label>
      {!editing && <label>Login · 3 a 40 letras minúsculas, números ou _
        <input name="username" required pattern="[a-z0-9_]{3,40}" /></label>}
      <label>Perfil<select name="role" defaultValue={editing?.role ?? "requester"}>
        {Object.entries(roles).map(([k, label]) => <option value={k} key={k}>{label}</option>)}
      </select></label>
      <label>{editing ? "Nova senha opcional" : "Senha"} · 12 a 128 caracteres
        <input type="password" autoComplete="new-password" name="password" required={!editing}
               minLength={12} maxLength={128} /></label>
      {editing && <>
        <label><input type="checkbox" name="active" value="yes" defaultChecked={editing.active} /> Conta ativa</label>
        <label><input type="checkbox" name="revoke" /> Revogar todas as sessões</label>
      </>}
      <div className="row"><button disabled={busy}>Salvar</button>
        <button type="button" className="secondary" disabled={busy} onClick={() => edit(undefined)}>Cancelar</button>
      </div>
    </form> : data && <>
      <ul>{data.items.map(u => <li key={u.id} className="row">
        <div><strong>{u.name}</strong> · {u.username}<br />
          {roles[u.role]} · {u.active ? "Ativa" : "Inativa"}</div>
        <button className="secondary" onClick={() => { edit(u); setMessage(""); }}>Editar</button>
      </li>)}</ul>
      <div className="row">
        <button disabled={page === 1} onClick={() => setPage(page - 1)}>Anterior</button>
        Página {page} · {data.total} contas
        <button disabled={10 * page >= data.total} onClick={() => setPage(page + 1)}>Próxima</button>
      </div>
    </>}
  </section>;
}
