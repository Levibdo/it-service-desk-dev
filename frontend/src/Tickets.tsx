import { delay, filterQuery } from "./presentation";
import { Dashboard, states, type Metrics } from "./Dashboard";
import { Health } from "./Health";
import { useEffect, useState, type FormEvent } from "react";
import { api, ApiError, type Account, type Session } from "./api";

type Page<T> = { items: T[]; total: number };
type Category = { id: number; name: string };
const priorities = {
  P1: "Serviço coletivo indisponível", P2: "Atividade essencial bloqueada",
  P3: "Com alternativa", P4: "Dúvida ou ajuste",
};
type Summary = {
  id: number; title: string; priority: keyof typeof priorities; category_name: string;
  requester_id: number; technician_id: number | null; created_at: string; status: keyof typeof states;
};
const outcomes = { pending: "No prazo", overdue: "Vencido", met: "Cumprido", late: "Concluído com atraso" };
const labels = {
  triage: "Confirmar triagem", assign: "Atribuir técnico", reassign: "Transferir chamado",
  start: "Iniciar atendimento", resolve: "Registrar solução", close: "Encerrar chamado",
};
type Detail = Summary & {
  description: string; response_due_at: string; resolution_due_at: string;
  response_sla: keyof typeof outcomes; resolution_sla: keyof typeof outcomes;
  response_delay_seconds: number; resolution_delay_seconds: number;
};
type Entry = {
  sequence: number; actor_id: number; at: string; technician_id: number | null;
  from_status: keyof typeof states | null; to_status: keyof typeof states; reason: string | null;
};
type Props = { dashboard?: boolean; session: Session; logout: (message: string) => void };

const format = (date: string) => new Date(date).toLocaleString("pt-BR", { timeZone: "UTC" });
const options = (labels: Record<string, string>) => Object.entries(labels).map(([k, v]) =>
  <option key={k} value={k}>{k.startsWith("P") ? k + " · " : ""}{v}</option>);

async function all<T>(path: string, token: string): Promise<T[]> {
  const rows: T[] = [];
  for (let page = 1; ; page++) {
    const result = await api<Page<T>>(path + "?page_size=100&page=" + page, token);
    rows.push(...result.items);
    if (!result.items.length || rows.length >= result.total) return rows;
  }
}

export function Tickets({ dashboard, session: { token, user }, logout }: Props) {
  const [categories, setCategories] = useState<Category[]>([]);
  const [techs, setTechs] = useState<Account[]>([]);
  const [filters, setFilters] = useState("");
  const [page, setPage] = useState(1);
  const [metrics, setMetrics] = useState<Metrics>();
  const [result, setResult] = useState<Page<Summary>>();
  const [selected, select] = useState<Detail | null>();
  const [history, setHistory] = useState<Entry[]>();
  const [revision, refresh] = useState(0);
  const [error, showError] = useState("");
  const [busy, setBusy] = useState(false);
  const admin = user.role === "admin";
  const requester = user.role === "requester";

  function failure(e: unknown) {
    if (e instanceof ApiError && e.status === 401) return logout(e.message);
    const messages: Record<number, string> = {
      404: "Chamado não encontrado ou sem acesso.",
      409: "O estado do chamado mudou. Volte à fila e consulte o chamado novamente.",
      422: "Confira os campos, o período e se a categoria e o técnico estão ativos.",
    };
    showError(e instanceof ApiError ? messages[e.status] ?? e.message : "Falha de comunicação.");
  }

  useEffect(() => {
    let current = true;
    setResult(undefined);
    setMetrics(undefined);
    async function load() {
      const [records, list, stats] = await Promise.all([
        dashboard ? undefined : api<Page<Summary>>("tickets?page_size=10&page=" + page + "&" + filters, token),
        all<Category>("categories", token),
        dashboard ? api<Metrics>("metrics?" + filters, token) : undefined,
      ]);
      if (current) {
        setCategories(list);
        setResult(records);
        setMetrics(stats);
      }
    }
    load().catch(e => { if (current) failure(e); });
    return () => { current = false; };
  }, [page, filters, revision, token, dashboard]);

  async function view(id: number) {
    setBusy(true);
    showError("");
    try {
      const detail = await api<Detail>("tickets/" + id, token);
      if (admin) {
        const accounts = await all<Account>("users", token);
        setTechs(accounts.filter(a => a.active && a.role === "technician"));
      }
      select(detail);
    } catch (e) { failure(e); }
    finally { setBusy(false); }
  }

  function back() {
    select(undefined);
    refresh(n => n + 1);
    showError("");
  }

  function filter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    showError("");
    setFilters(filterQuery(new FormData(event.currentTarget)));
    setPage(1);
    refresh(n => n + 1);
  }

  useEffect(() => {
    let current = true;
    setHistory(undefined);
    if (selected) {
      all<Entry>("tickets/" + selected.id + "/history", token)
        .then(rows => { if (current) setHistory(rows); })
        .catch(e => { if (current) failure(e); });
    }
    return () => { current = false; };
  }, [selected, token]);

  function nextAction(status: Summary["status"]) {
    switch (status) {
      case "open": return admin && "triage";
      case "triaged": return admin && "assign";
      case "assigned": return admin ? "reassign" : !requester && "start";
      case "in_progress": return admin ? "reassign" : !requester && "resolve";
      case "resolved": return (admin || requester) && "close";
      case "closed": return null;
    }
  }
  const action = selected && nextAction(selected.status);
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const fields = Object.fromEntries(new FormData(event.currentTarget));
    if (action && !window.confirm(labels[action] + " no chamado #" + selected?.id + "?")) return;
    const body = selected ? { action, reason: fields.reason,
      ...(fields.technician_id && { technician_id: Number(fields.technician_id) }) }
      : { ...fields, category_id: Number(fields.category_id) };
    setBusy(true);
    showError("");
    try {
      const path = selected ? "tickets/" + selected.id + "/actions" : "tickets";
      select(await api<Detail>(path, token, "POST", body));
    } catch (e) { failure(e); }
    finally { setBusy(false); }
  }

  const categoryOptions = categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>);
  return <section className="tickets">
    <div className="row">
      <h2>{dashboard ? "Visão geral" : selected ? "Chamado #" + selected.id : selected === null ? "Novo chamado" : "Chamados"}</h2>
      {dashboard ? <Health /> : selected !== undefined ? <button disabled={busy} className="secondary" onClick={back}>Voltar à fila</button>
        : requester && <button disabled={busy} onClick={() => { select(null); showError(""); }}>Novo chamado</button>}
    </div>
    {error && <p role="alert">{error}</p>}
    <div hidden={selected !== undefined}>
      <p>{admin ? "Todos os chamados" : requester ? "Seus chamados" : "Atribuídos a você"} · Horários em UTC</p>
      <form className="filters" onSubmit={filter}>
        <label>Pesquisar por título<input type="search" name="q" placeholder="Parte do título" maxLength={120} /></label>
        <label>Estado<select name="status"><option value="">Todos</option>{options(states)}</select></label>
        <label>Prioridade<select name="priority"><option value="">Todas</option>{options(priorities)}</select></label>
        <label>Categoria<select name="category_id"><option value="">Todas</option>{categoryOptions}</select></label>
        <details><summary>Mais filtros</summary><div className="advanced">
        <label>SLA de resposta<select name="response_sla"><option value="">Todos</option>{options(outcomes)}</select></label>
        <label>SLA de resolução<select name="resolution_sla"><option value="">Todos</option>{options(outcomes)}</select></label>
        <label>De (UTC)<input type="datetime-local" name="from" /></label>
        <label>Até, exclusivo (UTC)<input type="datetime-local" name="to" /></label>
        {!requester && <label>ID do solicitante<input type="number" name="requester_id" min="1" /></label>}
        {user.role !== "technician" && <label>ID do técnico<input type="number" name="technician_id" min="1" /></label>}
        </div></details>
        <button disabled={busy}>Filtrar</button>
        <button type="reset" className="secondary" onClick={() => {
          setPage(1); setFilters(""); showError(""); refresh(n => n + 1);
        }}>Limpar</button>
      </form>
      {dashboard ? metrics ? <Dashboard data={metrics} /> : !error && <p role="status">Carregando indicadores…</p> : result ? <>
        <p>{result.total} chamado(s) · Página {page}</p>
        {!result.items.length && <p>Nenhum chamado nesta página.</p>}
        <ul>{result.items.map(t => <li key={t.id} className="row">
          <div><strong>#{t.id} · {t.title}</strong><br />
            {t.category_name} · <span className={"status " + t.status}>{states[t.status]}</span> · {format(t.created_at)} UTC</div>
          <span className={"priority " + t.priority}>{t.priority}</span>
          <button disabled={busy} className="secondary" onClick={() => view(t.id)}>Consultar #{t.id}</button>
        </li>)}</ul>
        <div className="row">
          <button disabled={busy || page === 1} onClick={() => setPage(page - 1)}>Anterior</button>
          <button disabled={busy || page * 10 >= result.total} onClick={() => setPage(page + 1)}>Próxima</button>
        </div>
      </> : !error && <p role="status">Carregando…</p>}
    </div>
    {selected === null && requester && <form onSubmit={save}>
      <label>Título<input name="title" minLength={5} maxLength={120} required /></label>
      <label>Descrição<textarea name="description" rows={5} minLength={10} maxLength={2000} required /></label>
      <label>Categoria<select name="category_id" required><option value="">Selecione</option>{categoryOptions}</select></label>
      <label>Prioridade<select name="priority" required><option value="">Selecione</option>{options(priorities)}</select></label>
      <button disabled={busy}>Abrir chamado</button>
    </form>}
    {selected && <article>
      <h3>{selected.title}</h3><p>{selected.description}</p>
      <p>{states[selected.status]} · {selected.priority} · {selected.category_name}</p>
      <p>Solicitante #{selected.requester_id} · {selected.technician_id
        ? "Técnico #" + selected.technician_id : "Sem responsável"}</p>
      <dl>
        <div><dt>Abertura</dt><dd>{format(selected.created_at)} UTC</dd></div>
        <div><dt>Prazo de resposta</dt><dd>{format(selected.response_due_at)} UTC</dd></div>
        <div><dt>Prazo de resolução</dt><dd>{format(selected.resolution_due_at)} UTC</dd></div>
        <div><dt>Primeira resposta</dt><dd>{outcomes[selected.response_sla]} · {delay(selected.response_delay_seconds)}</dd></div>
        <div><dt>Resolução</dt><dd>{outcomes[selected.resolution_sla]} · {delay(selected.resolution_delay_seconds)}</dd></div>
      </dl>
      <button className="secondary" disabled={busy} onClick={() => view(selected.id)}>Atualizar chamado</button>
      {action && <form key={action + selected.technician_id} onSubmit={save}>
        {(action === "assign" || action === "reassign") && <label>Técnico responsável<select name="technician_id" required>
          <option value="">Selecione</option>
          {techs.filter(t => t.id !== selected.technician_id).map(t =>
            <option value={t.id} key={t.id}>{t.name} · {t.username} · #{t.id}</option>)}
        </select></label>}
        <label>{action === "start" ? "Primeira resposta" : action === "resolve" ? "Solução" :
          action === "close" ? "Confirmação" : "Motivo"}<input name="reason" required minLength={5} maxLength={500} /></label>
        <button disabled={busy}>{labels[action]}</button>
      </form>}
      <h3>Histórico</h3>
      {!history && !error && <p role="status">Carregando histórico…</p>}
      <ol>{history?.map(entry => <li key={entry.sequence}>
        <strong>{entry.from_status && states[entry.from_status] + " → "}{states[entry.to_status]}</strong>
        {entry.technician_id && " · Técnico #" + entry.technician_id}
        <br />Autor #{entry.actor_id} · {format(entry.at)} UTC
        {entry.reason && <p>{entry.reason}</p>}
      </li>)}</ol>
    </article>}
  </section>;
}
