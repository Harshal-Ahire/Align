import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, Icon, PageHeader } from "../components/ui";
import { api, streamRun } from "../lib/api";

const NODE_TO_CARD = { extract: "extractor", verify: "verifier", draft: "action", execute: "action" };
const INITIAL = { extractor: { status: "waiting" }, verifier: { status: "waiting" }, action: { status: "waiting" }, retry: null, warnings: [], log: [], end: null };

const clock = () => new Date().toLocaleTimeString([], { hour12: false });

function reduce(s, { type, data }) {
  const next = { ...s, log: [...s.log, { t: clock(), type, text: describe(type, data) }] };
  const card = NODE_TO_CARD[data.node];
  if (type === "node_started" && card) next[card] = { ...s[card], status: "running", error: null };
  if (type === "node_finished" && card) {
    let stat = "";
    if (data.node === "extract") stat = data.mode === "repair" ? `Repaired ${data.items} item${data.items === 1 ? "" : "s"}` : `${data.items} items found`;
    if (data.node === "verify") stat = `${data.counts.verified} verified · ${data.counts.flagged} flagged · ${data.counts.rejected} rejected`;
    if (data.node === "draft") stat = "1 email drafted";
    next[card] = { status: "done", stat, detail: `${data.seconds}s` };
  }
  if (type === "node_failed" && card) next[card] = { ...s[card], status: "failed", error: data.error };
  if (type === "retry") next.retry = data;
  if (type === "warning") next.warnings = [...s.warnings, data.message];
  if (["awaiting_approval", "run_failed", "run_cancelled", "run_completed"].includes(type)) next.end = { type, data };
  return next;
}

function describe(type, d) {
  switch (type) {
    case "node_started": return `${d.node} started`;
    case "node_finished": return `${d.node} finished in ${d.seconds}s (${d.usage?.calls ?? 0} model calls)`;
    case "retry": return `retry ${d.iteration}/${d.max}: ${d.count} item(s) sent back to the extractor`;
    case "warning": return d.message;
    case "run_failed": return d.error;
    default: return type.replace(/_/g, " ");
  }
}

function AgentCard({ title, state, idle, active }) {
  const { status, stat, detail, error } = state;
  return (
    <Card className={`flex flex-col gap-gutter-sm h-full ${status === "running" ? "border-primary shadow-[0_0_0_4px_rgba(79,70,229,0.08)]" : ""}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="font-title text-title-md">{title}</span>
        {status === "waiting" && <Badge tone="pending" icon="schedule">Pending</Badge>}
        {status === "running" && <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-primary-soft text-on-primary-soft font-label text-label-md"><span className="w-2 h-2 rounded-full bg-primary pulse-dot" />Running</span>}
        {status === "done" && <Badge tone="verified" icon="check_circle">Done</Badge>}
        {status === "failed" && <Badge tone="rejected" icon="error">Failed</Badge>}
      </div>
      <p className="font-title text-title-lg tabular-nums">{status === "running" ? active : status === "done" ? stat : status === "failed" ? "Stopped" : idle}</p>
      <p className="font-body text-body-sm text-text-muted">{error || (status === "done" ? `Finished in ${detail}` : "")}</p>
    </Card>
  );
}

export default function Run() {
  const { id } = useParams();
  const nav = useNavigate();
  const [state, setState] = useState(INITIAL);
  const [open, setOpen] = useState(false);
  const [loadError, setLoadError] = useState("");
  const ctl = useRef(null);

  useEffect(() => {
    let alive = true;
    api.run(id).then((r) => {
      if (!alive) return;
      if (r.status === "awaiting_approval" || r.status === "completed") return nav(`/runs/${id}/review`, { replace: true });
      ctl.current = new AbortController();
      streamRun(id, (ev) => alive && setState((s) => reduce(s, ev)), ctl.current.signal);
    }).catch((e) => alive && setLoadError(e.message));
    return () => { alive = false; ctl.current?.abort(); };
  }, [id, nav]);

  const end = state.end;
  useEffect(() => {
    if (end?.type !== "awaiting_approval") return;
    const t = setTimeout(() => nav(`/runs/${id}/review`), 1200);
    return () => clearTimeout(t);
  }, [end, id, nav]);

  const cancel = async () => { try { await api.cancel(id); } catch { /* already finished */ } nav("/new"); };
  const running = !end;
  const retry = state.retry;
  const failedCard = useMemo(() => ["extractor", "verifier", "action"].find((k) => state[k].status === "failed"), [state]);

  if (loadError) return <div className="max-w-[1120px] mx-auto"><ErrorBox onRetry={() => nav("/new")}>{loadError}</ErrorBox></div>;

  return (
    <div className="max-w-[1120px] mx-auto flex flex-col gap-gutter-lg">
      <PageHeader eyebrow="02 / LIVE RUN" title="Agents at work">
        {running && <Button variant="secondary" onClick={cancel}><Icon name="stop_circle" className="text-[16px]" />Cancel run</Button>}
      </PageHeader>

      {state.warnings.map((w) => (
        <div key={w} className="flex items-start gap-2 p-3 rounded border border-on-warning/25 bg-warning"><Icon name="warning" className="text-[18px] text-on-warning" /><p className="font-body text-body-sm text-on-surface">{w}</p></div>
      ))}

      <div className="relative pt-10">
        {retry && (
          <div className="hidden lg:flex flex-col items-center absolute top-0 left-[29%] -translate-x-1/2 z-10 pointer-events-none">
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full bg-warning text-on-warning border border-on-warning/20 font-label text-label-md shadow-sm">
              <Icon name="replay" className="text-[13px]" />Retry {retry.iteration}/{retry.max} · {retry.count} item{retry.count === 1 ? "" : "s"}
            </span>
            <svg width="160" height="28" viewBox="0 0 160 28" fill="none" aria-hidden="true">
              <path d="M148 26C128 6 32 6 12 26" stroke="#D97706" strokeWidth="1.5" strokeDasharray="4 3" />
              <path d="M18 25L10 26L12 18" stroke="#D97706" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
          </div>
        )}
        <div className="grid grid-cols-1 lg:grid-cols-[1fr_48px_1fr_48px_1fr] gap-gutter-md items-center">
          <AgentCard title="Extractor agent" state={state.extractor} idle="Waiting for the transcript" active="Reading the transcript…" />
          <div className="hidden lg:flex justify-center text-primary"><Icon name="arrow_forward" className="text-[24px]" /></div>
          <AgentCard title="Verifier agent" state={state.verifier} idle="Waiting for extracted items" active="Checking quotes against the transcript…" />
          <div className={`hidden lg:flex justify-center ${state.verifier.status === "done" ? "text-primary" : "text-border-strong"}`}><Icon name="arrow_forward" className="text-[24px]" /></div>
          <AgentCard title="Action agent" state={state.action} idle="Waiting for verified tasks" active="Drafting the recap email…" />
        </div>
      </div>

      {end?.type === "awaiting_approval" && (
        <Card className="flex flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex items-center gap-3"><Icon name="check_circle" className="text-[22px] text-on-verified" /><p className="font-title text-title-md">Ready for your review. Nothing has been sent.</p></div>
          <Button onClick={() => nav(`/runs/${id}/review`)}>Review results</Button>
        </Card>
      )}
      {end?.type === "run_failed" && (
        <ErrorBox onRetry={() => nav("/new")}>
          {end.data.error}{end.data.hint ? ` ${end.data.hint}` : ""}{failedCard ? ` (stopped in the ${failedCard} step)` : ""}
        </ErrorBox>
      )}
      {end?.type === "run_cancelled" && <ErrorBox onRetry={() => nav("/new")}>This run was cancelled.</ErrorBox>}

      <div className="bg-surface border border-border rounded-md card-ambient overflow-hidden">
        <button type="button" aria-expanded={open} onClick={() => setOpen(!open)}
          className="w-full px-5 py-3 flex items-center justify-between hover:bg-surface-muted transition-colors duration-state-change">
          <span className="flex items-center gap-2 font-mono text-mono-sm"><Icon name="terminal" className="text-[16px] text-primary" />Event log ({state.log.length})</span>
          <Icon name={open ? "expand_less" : "expand_more"} className="text-[18px] text-text-muted" />
        </button>
        {open && (
          <div className="px-5 py-3.5 border-t border-border bg-surface-muted font-mono text-mono-sm flex flex-col gap-1.5 tabular-nums max-h-60 overflow-y-auto">
            {state.log.map((l, i) => (
              <div key={i} className="flex gap-3 text-on-surface-muted"><span className="text-text-muted">[{l.t}]</span><span className={l.type === "retry" || l.type === "warning" ? "text-on-warning" : l.type.includes("fail") ? "text-on-rejected" : ""}>{l.text}</span></div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
