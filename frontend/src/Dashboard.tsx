import { percentage } from "./presentation";
export const states = {
  open: "Aberto", triaged: "Triado", assigned: "Atribuído",
  in_progress: "Em atendimento", resolved: "Resolvido", closed: "Encerrado",
};
type Compliance = {
  counts: { met: number; late: number; pending: number; overdue: number };
  percent: string | null;
};
export type Metrics = {
  total: number; active: number; states: Record<keyof typeof states, number>;
  priorities: Record<string, number>; categories: Record<string, number>;
  response: Compliance; resolution: Compliance;
};

function Performance({ title, data }: { title: string; data: Compliance }) {
  const { met, late, pending, overdue } = data.counts;
  return <section className="performance">
    <h3>{title}</h3>
    <div className="row"><strong>{percentage(data.percent)}</strong>
      <span>{met} de {met + late} no prazo</span></div>
    <div className="track" aria-hidden="true"><i style={{ width: (data.percent ?? 0) + "%" }} /></div>
    <div className="row"><span>Com atraso <b>{late}</b></span><span>Pendentes <b>{pending}</b></span>
      <span className={overdue ? "danger" : ""}>Vencidos <b>{overdue}</b></span></div>
  </section>;
}

function Bars({ title, counts, total }: { title: string; counts: Record<string, number>; total: number }) {
  return <section><h3>{title}</h3>
    {Object.entries(counts).map(([label, n]) => <div className="bar" key={label}>
      <span>{label}</span><div className="track"><i style={{ width: 100 * n / (total || 1) + "%" }} /></div>
      <b>{n}</b></div>)}
    {!Object.keys(counts).length && <p>Sem categorias neste recorte.</p>}
  </section>;
}

export function Dashboard({ data }: { data: Metrics }) {
  const s = data.states;
  const cards = { Total: data.total, "Fila ativa": data.active, Abertos: s.open,
    "Em atendimento": s.in_progress, Resolvidos: s.resolved, Encerrados: s.closed };
  const distribution = Object.fromEntries(Object.entries(states).map(([k, name]) => [name, s[k as keyof typeof states]]));
  return <div className="dashboard" aria-label="Indicadores" role="region">
    {!data.total && <p role="status">Nenhum chamado corresponde aos filtros.</p>}
    <div className="stats">{Object.entries(cards).map(([name, value]) =>
      <section key={name}><span>{name}</span><strong>{value}</strong></section>)}</div>
    <h3>Conformidade de SLA</h3>
    <p>Somente marcos concluídos entram no percentual. N/D indica que nenhum foi concluído.</p>
    <div className="pair"><Performance title="Primeira resposta" data={data.response} />
      <Performance title="Resolução" data={data.resolution} /></div>
    <div className="breakdown">
      <Bars title="Estado" counts={distribution} total={data.total} />
      <Bars title="Prioridade" counts={data.priorities} total={data.total} />
      <Bars title="Categoria" counts={data.categories} total={data.total} />
    </div>
  </div>;
}
