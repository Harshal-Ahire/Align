import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, Card, EmptyState, ErrorBox, Icon, PageHeader, Spinner, fmtDate } from "../components/ui";
import { api } from "../lib/api";

const FILTERS = [["all", "All"], ["pending", "Needs review"], ["open", "Open"], ["done", "Done"], ["overdue", "Overdue"]];
const PILL = {
  pending: <Badge tone="warning" icon="rate_review">Needs review</Badge>, open: <Badge tone="primary" icon="pending">Open</Badge>,
  done: <Badge tone="verified" icon="check_circle">Done</Badge>, overdue: <Badge tone="rejected" icon="error">Overdue</Badge>,
};

export default function History() {
  const nav = useNavigate();
  const [rows, setRows] = useState(null);
  const [filter, setFilter] = useState("all");
  const [error, setError] = useState("");
  const load = () => api.meetings().then(setRows).catch((e) => setError(e.message));
  useEffect(() => { load(); }, []);

  const go = (r) => nav(r.run_status === "running" ? `/runs/${r.run_id}` : `/runs/${r.run_id}/review`);
  const shown = (rows || []).filter((r) => filter === "all" || r.status === filter);

  return (
    <div className="max-w-[1120px] mx-auto flex flex-col gap-gutter-lg">
      <PageHeader eyebrow="05 / HISTORY" title="Meetings" />
      {error && <ErrorBox onRetry={() => { setError(""); load(); }}>{error}</ErrorBox>}
      <Card className="flex flex-col gap-gutter-md !p-0 overflow-hidden">
        <div className="px-card-pad pt-5 flex flex-wrap gap-1" role="group" aria-label="Filter by status">
          {FILTERS.map(([k, label]) => (
            <button key={k} type="button" aria-pressed={filter === k} onClick={() => setFilter(k)}
              className={`px-2.5 py-1 rounded-full font-label text-label-md transition-colors ${filter === k ? "bg-on-surface text-surface" : "bg-surface-subtle text-on-surface-muted hover:text-on-surface"}`}>{label}</button>
          ))}
        </div>
        {!rows && !error && <div className="flex justify-center py-12"><Spinner /></div>}
        {rows && rows.length === 0 && (
          <EmptyState icon="event_note" title="No meetings yet">Analyze your first transcript to see its tasks here.
            <span className="block mt-3"><Button onClick={() => nav("/new")}>Analyze a meeting</Button></span></EmptyState>
        )}
        {rows && rows.length > 0 && shown.length === 0 && <EmptyState icon="filter_alt_off" title="Nothing matches this filter">Try another status.</EmptyState>}
        {shown.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead><tr className="border-y border-border bg-surface-muted">
                {["Title", "Date", "Open tasks", "Status", ""].map((h) => <th key={h} scope="col" className="px-card-pad py-2.5 font-label text-label-md text-text-muted">{h}</th>)}
              </tr></thead>
              <tbody className="divide-y divide-border font-body text-body-sm">
                {shown.map((r) => (
                  <tr key={r.id} tabIndex={0} onClick={() => go(r)} onKeyDown={(e) => e.key === "Enter" && go(r)} className="cursor-pointer hover:bg-surface-muted focus:bg-surface-muted focus:outline-none">
                    <td className="px-card-pad py-3 font-medium text-on-surface">{r.title}</td>
                    <td className="px-card-pad py-3 text-text-muted tabular-nums whitespace-nowrap">{fmtDate(r.date)}</td>
                    <td className="px-card-pad py-3 tabular-nums">{r.open_tasks}</td>
                    <td className="px-card-pad py-3">{PILL[r.status] || <Badge>{r.run_status}</Badge>}</td>
                    <td className="px-card-pad py-3 text-right text-text-muted"><Icon name="chevron_right" className="text-[18px]" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </div>
  );
}
