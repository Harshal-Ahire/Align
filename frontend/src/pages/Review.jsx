import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Badge, Button, Card, ConfidenceBar, EmptyState, ErrorBox, Icon, PageHeader, Spinner, fmtDate, useToast } from "../components/ui";
import { api } from "../lib/api";

export const storeKey = (id) => `align:items:${id}`;
const TABS = [["verified", "Verified"], ["flagged", "Flagged"], ["rejected", "Rejected"]];
const cell = "px-3 py-3.5";
const iconBtn = "p-1 rounded text-text-muted hover:text-on-surface hover:bg-surface-subtle transition-colors";

function Evidence({ turns, item }) {
  const ref = useRef(null);
  const idx = item?.turn ?? -1;
  const [lo, hi] = idx >= 0 ? [Math.max(0, idx - 4), idx + 5] : [0, 0];
  const shown = idx >= 0 ? turns.slice(lo, hi) : [];
  useEffect(() => { ref.current?.scrollIntoView({ block: "nearest" }); }, [item?.id]);

  const mark = (text) => {
    const q = (item?.quote || "").trim();
    const at = q ? text.toLowerCase().indexOf(q.toLowerCase()) : -1;
    if (at < 0) return <mark className="bg-evidence-mark text-on-surface px-1 rounded-sm">{text}</mark>;
    return <>{text.slice(0, at)}<mark className="bg-evidence-mark text-on-surface px-1 rounded-sm">{text.slice(at, at + q.length)}</mark>{text.slice(at + q.length)}</>;
  };

  return (
    <aside className="lg:sticky lg:top-24 bg-surface border border-border rounded-md p-card-pad card-ambient flex flex-col gap-gutter-md">
      <div className="flex items-center justify-between gap-2 pb-3 border-b border-border">
        <div className="flex items-center gap-2"><Icon name="format_quote" className="text-[18px] text-primary" /><h2 className="font-title text-title-md">Source evidence</h2></div>
        {item && <span className="font-mono text-mono-eyebrow uppercase text-on-surface-muted">{item.turn >= 0 ? "Grounded" : "No source"}</span>}
      </div>
      {!item && <p className="font-body text-body-sm text-text-muted">Select a task to see the exact transcript lines it came from.</p>}
      {item && (
        <>
          <div className="flex items-center justify-between">
            <span className="font-label text-label-md">{item.speaker || "No speaker"}</span>
            <span className="font-mono text-mono-sm text-text-muted tabular-nums">{item.timestamp || "--:--"}</span>
          </div>
          {item.turn >= 0 ? (
            <div className="max-h-[300px] overflow-y-auto p-3.5 rounded bg-surface-muted border border-border font-body text-body-sm text-on-surface-muted leading-relaxed flex flex-col gap-2">
              {lo > 0 && <span className="text-text-muted">…</span>}
              {shown.map((t) => (
                <div key={t.i} ref={t.i === idx ? ref : null} className={`p-2 rounded ${t.i === idx ? "bg-surface border border-border" : ""}`}>
                  <div className="flex justify-between gap-2 mb-0.5"><span className="font-label text-label-md text-on-surface">{t.speaker}</span><span className="font-mono text-mono-sm tabular-nums">{t.ts}</span></div>
                  <p className={t.i === idx ? "text-on-surface" : ""}>{t.i === idx ? mark(t.text) : t.text}</p>
                </div>
              ))}
              {hi < turns.length && <span className="text-text-muted">…</span>}
            </div>
          ) : (
            <p className="font-body text-body-sm text-text-muted">{item.quote ? `Quote not found in the transcript: "${item.quote}"` : "Added by you, so there is no transcript quote."}</p>
          )}
          {(item.status === "rejected" || item.status === "flagged") && item.reason && (
            <div className={`p-3 rounded border flex items-start gap-2 ${item.status === "rejected" ? "bg-rejected border-on-rejected/15 text-on-rejected" : "bg-warning border-on-warning/20 text-on-warning"}`}>
              <Icon name="info" className="text-[16px] mt-0.5" />
              <p className="font-body text-body-sm">{item.status === "rejected" ? "Rejected reason" : "Why it was flagged"}: {item.reason}</p>
            </div>
          )}
        </>
      )}
    </aside>
  );
}

export default function Review() {
  const { id } = useParams();
  const nav = useNavigate();
  const toast = useToast();
  const [run, setRun] = useState(null);
  const [items, setItems] = useState([]);
  const [done, setDone] = useState({});
  const [tab, setTab] = useState("verified");
  const [sel, setSel] = useState(null);
  const [editing, setEditing] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api.run(id).then((r) => {
      if (r.status === "running") return nav(`/runs/${id}`, { replace: true });
      if (r.status === "failed") return setError(r.error || "This run failed.");
      let saved = null;
      try { saved = JSON.parse(sessionStorage.getItem(storeKey(id))); } catch { /* ignore */ }
      const list = r.status === "completed" || !saved ? r.items : saved;
      setRun(r); setItems(list); setDone(r.done || {});
      setSel(list.find((i) => i.status === "flagged")?.id || list[0]?.id || null);
      setTab(list.some((i) => i.status === "flagged") ? "flagged" : "verified");
    }).catch((e) => setError(e.message));
  }, [id, nav]);

  const readOnly = run?.status === "completed";
  useEffect(() => { if (run && !readOnly) sessionStorage.setItem(storeKey(id), JSON.stringify(items)); }, [items, run, readOnly, id]);

  const owners = useMemo(() => {
    const names = [...(run?.attendees || []).map((a) => a.name), ...new Set((run?.turns || []).map((t) => t.speaker))];
    return [...new Set([...names.filter((n) => n && n !== "Unknown"), "Unassigned"])];
  }, [run]);

  if (error) return <div className="max-w-[1240px] mx-auto"><ErrorBox onRetry={() => nav("/history")}>{error}</ErrorBox></div>;
  if (!run) return <div className="flex justify-center py-24"><Spinner /></div>;

  const count = (s) => items.filter((i) => i.status === s).length;
  const patch = (iid, p) => setItems((all) => all.map((i) => (i.id === iid ? { ...i, ...p } : i)));
  const selected = items.find((i) => i.id === sel);
  const rows = items.filter((i) => i.status === tab);
  const flagged = count("flagged"), verified = count("verified");

  const addTask = () => {
    const nid = "manual-" + Math.random().toString(36).slice(2, 8);
    setItems((all) => [...all, { id: nid, task: "New action item", owner: "Unassigned", deadline: null, deadline_text: null, quote: "", speaker: "", timestamp: "", turn: -1, confidence: 1, status: "verified", reason: "" }]);
    setTab("verified"); setSel(nid); setEditing(nid);
  };
  const toggleDone = async (iid, value) => {
    setDone((d) => ({ ...d, [iid]: value }));
    try { await api.setDone(`${id}-${iid}`, value); } catch (e) { setDone((d) => ({ ...d, [iid]: !value })); toast(e.message, "rejected"); }
  };

  return (
    <div className="max-w-[1240px] mx-auto flex flex-col gap-gutter-lg">
      <PageHeader eyebrow={readOnly ? "APPROVED MEETING" : "03 / REVIEW"} title={readOnly ? "Action items" : "Check the tasks against the transcript"}>
        {readOnly && <Link to={`/runs/${id}/send`} className="font-label text-label-lg text-primary hover:underline">View send receipt</Link>}
      </PageHeader>

      <div className="grid grid-cols-1 lg:grid-cols-[1.85fr_1fr] gap-gutter-lg items-start">
        <div className="flex flex-col gap-gutter-lg min-w-0">
          <Card className="flex flex-col gap-gutter-md">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-title text-title-lg">{run.title}</h2>
              <span className="font-mono text-mono-sm text-text-muted tabular-nums">{fmtDate(run.date)}</span>
            </div>
            {run.injection?.length > 0 && (
              <div className="flex items-start gap-2 p-3 rounded border border-on-warning/25 bg-warning">
                <Icon name="warning" className="text-[18px] text-on-warning" />
                <p className="font-body text-body-sm">{run.injection.length} line(s) in this transcript read like instructions to an AI. Align treated them as ordinary speech.</p>
              </div>
            )}
            <p className="font-body text-body-md text-on-surface-muted leading-relaxed">{run.summary || "No summary was produced."}</p>
            {run.decisions?.length > 0 && (
              <div className="pt-2 border-t border-border">
                <span className="font-label text-label-md text-on-surface-muted block mb-2">Decisions</span>
                <ul className="list-disc pl-5 flex flex-col gap-1 font-body text-body-sm">{run.decisions.map((d) => <li key={d.text}>{d.text}</li>)}</ul>
              </div>
            )}
          </Card>

          <article className="bg-surface border border-border rounded-md card-ambient overflow-hidden">
            <div className="px-card-pad pt-4 border-b border-border flex flex-wrap items-center justify-between gap-gutter-sm">
              <div className="flex items-center gap-2" role="tablist" aria-label="Task status">
                {TABS.map(([key, label]) => (
                  <button key={key} type="button" role="tab" aria-selected={tab === key} onClick={() => setTab(key)}
                    className={`px-3 py-2 border-b-2 font-label text-label-md ${tab === key ? "border-primary text-primary" : "border-transparent text-text-muted hover:text-on-surface"}`}>
                    {label} ({count(key)})
                  </button>
                ))}
              </div>
              <span className="font-body text-body-sm text-text-muted pb-2">Select a row to see its evidence</span>
            </div>

            {rows.length === 0 ? (
              <EmptyState icon={tab === "rejected" ? "block" : "task_alt"} title={`No ${tab} tasks`}>
                {tab === "verified" ? "Nothing here yet. Approve flagged items or add a task." : tab === "flagged" ? "Every item passed verification." : "The verifier didn't reject anything."}
              </EmptyState>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse">
                  <thead>
                    <tr className="border-b border-border bg-surface-muted">
                      {[readOnly ? "Done" : "", "Task", "Owner", "Deadline", "Confidence", "Status", ""].map((h, i) => (
                        <th key={i} scope="col" className="px-3 py-3 font-label text-label-md text-text-muted">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {rows.map((it) => (
                      <tr key={it.id} aria-selected={sel === it.id} onClick={() => setSel(it.id)}
                        className={`cursor-pointer transition-colors duration-state-change ${sel === it.id ? "bg-primary-soft/40 ring-1 ring-inset ring-primary/40" : it.status === "flagged" ? "bg-warning-row hover:bg-warning" : it.status === "rejected" ? "bg-rejected/40" : "hover:bg-surface-muted"}`}>
                        <td className="pl-4 pr-1 py-3.5 w-10" onClick={(e) => e.stopPropagation()}>
                          {readOnly && <input type="checkbox" aria-label={`Mark "${it.task}" done`} checked={!!done[it.id]} onChange={(e) => toggleDone(it.id, e.target.checked)} className="rounded border-border-strong text-primary focus:ring-primary" />}
                        </td>
                        <td className={`${cell} font-label text-label-lg min-w-[220px]`} onClick={(e) => { if (!readOnly && it.status !== "rejected") { e.stopPropagation(); setSel(it.id); setEditing(it.id); } }}>
                          {editing === it.id ? (
                            <input autoFocus defaultValue={it.task} maxLength={300} aria-label="Task"
                              onBlur={(e) => { patch(it.id, { task: e.target.value.trim() || it.task }); setEditing(null); }}
                              onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") setEditing(null); }}
                              className="w-full px-2 py-1 rounded border border-primary bg-surface font-label text-label-lg focus:outline-none focus:ring-1 focus:ring-primary" />
                          ) : (
                            <span className={readOnly || it.status === "rejected" ? "" : "cursor-text"} title={readOnly ? "" : "Click to edit"}>{it.task}</span>
                          )}
                          {it.reason && it.status !== "verified" && <p className="font-body text-body-sm text-text-muted mt-0.5 font-normal">{it.reason}</p>}
                        </td>
                        <td className={cell} onClick={(e) => e.stopPropagation()}>
                          <select aria-label={`Owner for ${it.task}`} disabled={readOnly || it.status === "rejected"} value={it.owner} onChange={(e) => patch(it.id, { owner: e.target.value })}
                            className="pl-2.5 pr-8 py-1 rounded-full border border-border bg-surface-muted font-body text-body-sm focus:border-primary focus:ring-1 focus:ring-primary">
                            {[...new Set([...owners, it.owner])].map((o) => <option key={o}>{o}</option>)}
                          </select>
                        </td>
                        <td className={`${cell} whitespace-nowrap`} onClick={(e) => e.stopPropagation()}>
                          <input type="date" aria-label={`Deadline for ${it.task}`} disabled={readOnly || it.status === "rejected"} value={it.deadline || ""} onChange={(e) => patch(it.id, { deadline: e.target.value || null })}
                            className="px-2 py-1 rounded border border-transparent hover:border-border bg-transparent font-body text-body-sm text-on-surface-muted tabular-nums focus:border-primary focus:ring-1 focus:ring-primary" />
                          {it.deadline_text && <p className="font-body text-body-sm text-text-muted px-2">“{it.deadline_text}”</p>}
                        </td>
                        <td className={cell}><ConfidenceBar value={it.confidence} /></td>
                        <td className={cell}>
                          {it.status === "verified" && <Badge tone="verified" icon="check_circle">Verified</Badge>}
                          {it.status === "flagged" && <Badge tone="warning" icon="warning">Check this</Badge>}
                          {it.status === "rejected" && <Badge tone="rejected" icon="cancel">Rejected</Badge>}
                        </td>
                        <td className="px-4 py-3.5 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                          {!readOnly && (
                            <>
                              {it.status === "flagged" && <button type="button" className={`${iconBtn} hover:text-on-verified`} aria-label={`Approve ${it.task}`} title="Approve" onClick={() => patch(it.id, { status: "verified", reason: "" })}><Icon name="check" className="text-[18px]" /></button>}
                              {it.status === "flagged" && <button type="button" className={`${iconBtn} hover:text-on-rejected`} aria-label={`Reject ${it.task}`} title="Reject" onClick={() => patch(it.id, { status: "rejected", reason: "Rejected by you." })}><Icon name="close" className="text-[18px]" /></button>}
                              {it.status === "rejected" && <button type="button" className={iconBtn} aria-label={`Restore ${it.task}`} title="Restore for review" onClick={() => patch(it.id, { status: "flagged", reason: "Restored by you; please check." })}><Icon name="undo" className="text-[16px]" /></button>}
                              <button type="button" className={`${iconBtn} hover:text-on-rejected`} aria-label={`Delete ${it.task}`} title="Delete" onClick={() => { setItems((all) => all.filter((x) => x.id !== it.id)); if (sel === it.id) setSel(null); }}><Icon name="delete_outline" className="text-[16px]" /></button>
                            </>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {!readOnly && (
              <div className="px-4 py-3 border-t border-border bg-surface-muted/50">
                <button type="button" onClick={addTask} className="inline-flex items-center gap-1.5 font-label text-label-md text-primary hover:text-on-primary-soft"><Icon name="add" className="text-[16px]" />Add task</button>
              </div>
            )}
          </article>
        </div>
        <Evidence turns={run.turns || []} item={selected} />
      </div>

      {!readOnly && (
        <div className="sticky bottom-4 z-40 bg-surface border border-border rounded-md px-card-pad py-4 card-ambient flex flex-wrap items-center justify-between gap-gutter-md">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
            <span className="flex items-center gap-3"><span className="w-2.5 h-2.5 rounded-full bg-on-verified" /><span className="font-label text-label-lg tabular-nums">{verified} {verified === 1 ? "task" : "tasks"}, 1 recap email pending</span></span>
            {flagged > 0 && <span className="flex items-center gap-1.5 font-label text-label-md text-on-warning"><Icon name="warning" className="text-[16px]" />Resolve {flagged} flagged {flagged === 1 ? "item" : "items"} before sending</span>}
          </div>
          <Button disabled={flagged > 0 || verified === 0} onClick={() => nav(`/runs/${id}/send`)}>Review and send</Button>
        </div>
      )}
    </div>
  );
}
