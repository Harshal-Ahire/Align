import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, Icon, PageHeader, Spinner, useToast } from "../components/ui";
import { api, streamRun } from "../lib/api";
import { storeKey } from "./Review";

const KINDS = [
  ["email", "mail", (n) => "Recap email"],
  ["trello", "view_kanban", (n) => `${n} Trello ${n === 1 ? "card" : "cards"}`],
  ["calendar", "calendar_today", (n) => `${n} calendar ${n === 1 ? "event" : "events"}`],
];

function Receipt({ results, onRetry, retrying }) {
  const total = results.length, ok = results.filter((r) => r.status === "ok").length, dry = results.filter((r) => r.status === "dry_run").length;
  return (
    <>
      <div className="flex flex-col gap-3">
        {KINDS.map(([kind, icon, label]) => {
          const rs = results.filter((r) => r.kind === kind);
          if (!rs.length) return null;
          const failed = rs.filter((r) => r.status === "failed"), dryRs = rs.filter((r) => r.status === "dry_run");
          const link = rs.find((r) => r.url)?.url;
          const tone = failed.length ? "border-on-rejected/25 bg-rejected/50" : "border-border bg-surface-muted";
          return (
            <div key={kind} className={`flex items-center justify-between gap-3 p-3.5 rounded border ${tone}`}>
              <div className="flex items-center gap-2.5">
                <Icon name={failed.length ? "error" : dryRs.length === rs.length ? "visibility" : "check_circle"} className={`text-[18px] ${failed.length ? "text-on-rejected" : dryRs.length === rs.length ? "text-on-surface-muted" : "text-on-verified"}`} />
                <div>
                  <p className="font-body text-body-md">{label(rs.length)}</p>
                  {failed.length > 0 && <p className="font-body text-body-sm text-on-rejected">{failed.length} failed: {failed[0].detail}</p>}
                  {!failed.length && dryRs.length > 0 && <p className="font-body text-body-sm text-text-muted">{dryRs[0].detail} <Link to="/settings" className="text-primary hover:underline">Connect it</Link></p>}
                </div>
              </div>
              {failed.length > 0 ? (
                <Button variant="danger" className="!px-3 !py-1.5" disabled={retrying === kind} onClick={() => onRetry(kind)}>{retrying === kind ? <Spinner /> : "Retry"}</Button>
              ) : link ? (
                <a href={link} target="_blank" rel="noreferrer" className="font-label text-label-md text-on-verified hover:underline whitespace-nowrap">Done · Open ↗</a>
              ) : dryRs.length === rs.length ? <Badge tone="pending">Previewed</Badge> : <Badge tone="verified" icon="check_circle">Done</Badge>}
            </div>
          );
        })}
      </div>
      <p className="font-label text-label-md text-on-surface-muted pt-3 border-t border-border">
        {ok} of {total} actions completed{dry > 0 ? `, ${dry} previewed only (nothing was sent)` : ""}
      </p>
    </>
  );
}

export default function Send() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const [run, setRun] = useState(null);
  const [items, setItems] = useState([]);
  const [draft, setDraft] = useState(null);
  const [prev, setPrev] = useState(null);
  const [sel, setSel] = useState({ email: true, trello: true, calendar: true });
  const [phase, setPhase] = useState("compose");
  const [results, setResults] = useState([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [retrying, setRetrying] = useState("");
  const ctl = useRef(null);

  useEffect(() => {
    api.run(id).then((r) => {
      if (r.status === "running") return nav(`/runs/${id}`, { replace: true });
      setRun(r);
      let saved = null;
      try { saved = JSON.parse(sessionStorage.getItem(storeKey(id))); } catch { /* ignore */ }
      setItems(r.status === "completed" ? r.items : saved || r.items);
      setDraft(r.drafts?.[0] || { to: [], subject: "", body: "", tone: "formal" });
      if (r.status === "completed") { setResults(r.results || []); setPhase("receipt"); }
    }).catch((e) => setError(e.message));
    return () => ctl.current?.abort();
  }, [id, nav]);

  const verified = useMemo(() => items.filter((i) => i.status === "verified"), [items]);
  const counts = { email: draft?.to?.length ? 1 : 0, trello: verified.length, calendar: verified.filter((i) => i.deadline).length };

  if (error && !run) return <div className="max-w-[1120px] mx-auto"><ErrorBox onRetry={() => nav("/history")}>{error}</ErrorBox></div>;
  if (!run || !draft) return <div className="flex justify-center py-24"><Spinner /></div>;

  const retone = async (tone) => {
    if (tone === draft.tone) return;
    setBusy(true);
    try {
      const d = await api.draft(id, tone);
      setPrev(draft); setDraft({ ...draft, subject: d.subject, body: d.body, tone });
    } catch (e) { toast(e.message, "rejected"); }
    setBusy(false);
  };

  const confirm = async () => {
    setBusy(true); setError("");
    try {
      await api.approve(id, {
        items: verified, selected: sel,
        draft: { to: sel.email ? draft.to : [], subject: draft.subject, body: draft.body, tone: draft.tone },
      });
      setPhase("executing"); setResults([]);
      ctl.current = new AbortController();
      streamRun(id, ({ type, data }) => {
        if (type === "action_result") setResults((rs) => [...rs.filter((r) => r.id !== data.id), data]);
        if (type === "run_completed") { setPhase("receipt"); sessionStorage.removeItem(storeKey(id)); ctl.current?.abort(); }
        if (type === "run_failed") { setError(`${data.error} ${data.hint || ""}`); setPhase("compose"); ctl.current?.abort(); }
      }, ctl.current.signal);
    } catch (e) { setError(e.message); }
    setBusy(false);
  };

  const retry = async (kind) => {
    setRetrying(kind);
    try { setResults((await api.retry(id, kind)).results); } catch (e) { toast(e.message, "rejected"); }
    setRetrying("");
  };

  const field = "w-full px-3 py-2 rounded border border-border bg-surface-muted font-body text-body-sm focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none";
  const none = verified.length === 0 && !counts.email;
  return (
    <div className="max-w-[1120px] mx-auto flex flex-col gap-gutter-lg">
      <PageHeader eyebrow="04 / SEND" title={phase === "compose" ? "Review the drafts and approve" : "Results"}>
        <Link to={`/runs/${id}/review`} className="font-label text-label-lg text-primary hover:underline">Back to tasks</Link>
      </PageHeader>
      {error && <ErrorBox>{error}</ErrorBox>}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-gutter-lg items-start">
        <Card className="flex flex-col gap-gutter-md">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="font-title text-title-lg">Team recap email</h2>
            <div className="inline-flex p-0.5 rounded-full bg-surface-subtle border border-border" role="group" aria-label="Email tone">
              {["formal", "casual"].map((t) => (
                <button key={t} type="button" disabled={busy || phase !== "compose"} onClick={() => retone(t)}
                  className={`px-3 py-1 rounded-full font-label text-label-md capitalize transition-colors duration-state-change ${draft.tone === t ? "bg-surface text-on-surface shadow-sm" : "text-on-surface-muted hover:text-on-surface"}`}>{t}</button>
              ))}
            </div>
          </div>
          {prev && phase === "compose" && <button type="button" className="self-start font-label text-label-md text-primary hover:underline" onClick={() => { setDraft(prev); setPrev(null); }}>Undo tone change</button>}
          <div className="flex flex-col gap-2.5 text-body-sm">
            <div className="flex items-start gap-2 pb-2 border-b border-border">
              <span className="font-label text-label-md text-text-muted w-14 pt-1">To</span>
              <div className="flex flex-wrap gap-1.5">
                {draft.to.length === 0 && <span className="text-text-muted pt-1">No attendee emails were added, so the recap will be skipped.</span>}
                {draft.to.map((e) => (
                  <span key={e} className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-surface-subtle">{e}
                    {phase === "compose" && <button type="button" aria-label={`Remove ${e}`} onClick={() => setDraft({ ...draft, to: draft.to.filter((x) => x !== e) })} className="text-on-surface-muted hover:text-on-surface">×</button>}
                  </span>
                ))}
              </div>
            </div>
            <label className="flex items-center gap-2 pb-2 border-b border-border">
              <span className="font-label text-label-md text-text-muted w-14">Subject</span>
              <input value={draft.subject} disabled={phase !== "compose"} onChange={(e) => setDraft({ ...draft, subject: e.target.value })} className="flex-1 border-0 p-0 text-body-sm font-medium focus:ring-0 bg-transparent" />
            </label>
            <label className="pt-1"><span className="sr-only">Email body</span>
              <textarea rows={11} value={draft.body} disabled={phase !== "compose"} onChange={(e) => setDraft({ ...draft, body: e.target.value })} className={`${field} leading-relaxed`} />
            </label>
          </div>
        </Card>

        <Card className="flex flex-col gap-gutter-lg">
          <header className="flex items-center justify-between gap-2 pb-3 border-b border-border">
            <div>
              <h2 className="font-title text-title-lg">{phase === "compose" ? "Approve side effects" : "Execution receipt"}</h2>
              <p className="font-body text-body-sm text-text-muted">{phase === "compose" ? "External tools run only after you confirm." : "What happened in your connected tools."}</p>
            </div>
            <Icon name="verified_user" className="text-[22px] text-primary" />
          </header>

          {phase === "compose" && (
            <>
              <div className="flex flex-col gap-3">
                {KINDS.map(([kind, icon, label]) => (
                  <label key={kind} className={`flex items-center gap-3 p-3.5 rounded border border-border bg-surface-muted ${counts[kind] ? "cursor-pointer hover:border-primary/40" : "opacity-60"} transition-colors`}>
                    <input type="checkbox" disabled={!counts[kind]} checked={!!counts[kind] && sel[kind]} onChange={(e) => setSel({ ...sel, [kind]: e.target.checked })} className="rounded border-border-strong text-primary focus:ring-primary" />
                    <Icon name={icon} className="text-[18px] text-on-surface-muted" />
                    <span className="font-body text-body-md">{kind === "email" ? `Send recap to ${draft.to.length} ${draft.to.length === 1 ? "attendee" : "attendees"}` : `Create ${label(counts[kind])}`}{!counts[kind] && kind !== "email" ? " (none to create)" : ""}</span>
                  </label>
                ))}
              </div>
              <footer className="flex items-center justify-end gap-gutter-sm pt-3 border-t border-border">
                <Button variant="secondary" onClick={() => nav(`/runs/${id}/review`)}>Back</Button>
                <Button disabled={busy || none} onClick={confirm}>{busy ? <Spinner /> : "Confirm and execute"}</Button>
              </footer>
            </>
          )}
          {phase === "executing" && <div className="flex items-center gap-3 py-4"><Spinner /><span className="font-body text-body-md">Running your approved actions…</span></div>}
          {(phase === "executing" || phase === "receipt") && results.length > 0 && <Receipt results={results} onRetry={retry} retrying={retrying} />}
          {phase === "receipt" && results.length === 0 && <p className="font-body text-body-md text-on-surface-muted">No actions were selected, so nothing was sent or created.</p>}
          {phase === "receipt" && <Button variant="secondary" onClick={() => nav("/history")}>Go to history</Button>}
        </Card>
      </div>
    </div>
  );
}
