import { useEffect, useState } from "react";
import { Card, EmptyState, ErrorBox, PageHeader, Spinner } from "../components/ui";
import { api } from "../lib/api";

const pct = (v) => `${(v * 100).toFixed(1)}%`;
const sign = (v, unit) => (v == null ? "n/a" : `${v > 0 ? "+" : ""}${v}${unit}`);

const Tile = ({ label, value, sub }) => (
  <div className="p-3 rounded border border-border bg-surface-muted flex flex-col gap-0.5">
    <span className="font-label text-label-md text-text-muted">{label}</span>
    <span className="font-title text-title-lg tabular-nums">{value}</span>
    {sub && <span className="font-mono text-mono-sm text-text-muted tabular-nums">{sub}</span>}
  </div>
);

export default function Metrics() {
  const [m, setM] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => { api.metrics().then(setM).catch((e) => setError(e.message)); }, []);

  if (error) return <div className="max-w-[1120px] mx-auto"><ErrorBox>{error}</ErrorBox></div>;
  if (!m) return <div className="flex justify-center py-24"><Spinner /></div>;
  if (!m.available) {
    return (
      <div className="max-w-[1120px] mx-auto flex flex-col gap-gutter-lg">
        <PageHeader eyebrow="07 / METRICS" title="Verifier quality" />
        <Card><EmptyState icon="monitoring" title="No eval results yet">
          Run <span className="font-mono text-mono-sm">python evals/run_eval.py --update-baseline</span> with an API key set. The results appear here.
        </EmptyState></Card>
      </div>
    );
  }
  const on = m.verifier_on, off = m.verifier_off, d = m.delta;
  const scale = Math.max(on.hallucination_rate, off.hallucination_rate, 0.01);
  return (
    <div className="max-w-[1120px] mx-auto flex flex-col gap-gutter-lg">
      <PageHeader eyebrow="07 / METRICS" title="Verifier quality">
        <span className="font-mono text-mono-sm text-text-muted">n = {on.n_transcripts} transcripts · {on.n_gold} gold items{m.commit ? ` · ${m.commit}` : ""}</span>
      </PageHeader>
      {m.mock && <ErrorBox>These numbers came from the offline test model, not a real LLM. They check the harness only.</ErrorBox>}
      <Card className="flex flex-col gap-gutter-lg">
        <div className="grid grid-cols-2 md:grid-cols-5 gap-2.5">
          <Tile label="Precision" value={pct(on.precision)} sub={`95% CI ${pct(on.ci95.precision[0])} to ${pct(on.ci95.precision[1])}`} />
          <Tile label="Recall" value={pct(on.recall)} sub={`95% CI ${pct(on.ci95.recall[0])} to ${pct(on.ci95.recall[1])}`} />
          <Tile label="Hallucination" value={pct(on.hallucination_rate)} />
          <Tile label="Cost per run" value={`$${on.cost_per_run.toFixed(4)}`} sub="list-price equivalent" />
          <Tile label="p95 latency" value={`${on.p95_latency_s}s`} />
        </div>
        <div className="p-4 rounded border border-border bg-surface-muted flex flex-col gap-3">
          <span className="font-label text-label-md text-on-surface-muted">Hallucination rate with and without the verifier</span>
          {[["Verifier off", off.hallucination_rate, "bg-border-strong"], ["Verifier on", on.hallucination_rate, "bg-primary"]].map(([label, v, c]) => (
            <div key={label} className="flex flex-col gap-1">
              <div className="flex justify-between font-body text-body-sm"><span>{label}</span><span className="font-mono text-mono-sm tabular-nums">{pct(v)}</span></div>
              <div className="w-full h-2.5 rounded-full bg-surface border border-border overflow-hidden"><div className={`h-full rounded-full ${c}`} style={{ width: `${(v / scale) * 100}%` }} /></div>
            </div>
          ))}
          <p className="font-body text-body-sm text-on-surface-muted">
            Verifier effect: hallucinations {sign(d.hallucination_rate_pp, " pts")}, precision {sign(d.precision_pp, " pts")}, recall {sign(d.recall_pp, " pts")}, cost {sign(d.cost_pct, "%")}, p95 latency {sign(d.latency_pct, "%")}.
          </p>
        </div>
        <div className="overflow-x-auto border border-border rounded">
          <table className="w-full text-left border-collapse">
            <thead><tr className="border-b border-border bg-surface-muted">{["Transcript", "Gold", "Predicted", "Correct", "Hallucinated", "Repair rounds"].map((h) => <th key={h} scope="col" className="px-3 py-2 font-label text-label-md text-text-muted">{h}</th>)}</tr></thead>
            <tbody className="divide-y divide-border font-mono text-mono-sm tabular-nums">
              {on.per_example.map((e) => <tr key={e.id}><td className="px-3 py-2">{e.id}</td><td className="px-3 py-2">{e.gold}</td><td className="px-3 py-2">{e.pred}</td><td className="px-3 py-2">{e.tp}</td><td className="px-3 py-2">{e.hallucinated}</td><td className="px-3 py-2">{e.repair_rounds}</td></tr>)}
            </tbody>
          </table>
        </div>
        <p className="font-body text-body-sm text-text-muted">Last run {new Date(m.generated_at).toLocaleString()}. Small test sets give wide confidence intervals, so read the ranges, not just the headline numbers.</p>
      </Card>
    </div>
  );
}
