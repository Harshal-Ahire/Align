import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Badge, Button, Card, ErrorBox, PageHeader, Spinner, useToast } from "../components/ui";
import { api } from "../lib/api";

const field = "w-full px-3 py-2 rounded border border-border bg-surface font-body text-body-sm focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none";

function Integration({ name, connected, note, children }) {
  return (
    <div className={`p-4 rounded border border-border flex flex-col justify-between gap-3 ${connected ? "bg-surface-muted" : "bg-surface"}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="font-title text-title-md">{name}</span>
        {connected ? <Badge tone="verified" icon="check_circle">Connected</Badge> : <Badge tone="pending" icon="link_off">Not linked</Badge>}
      </div>
      {note && <p className="font-body text-body-sm text-text-muted">{note}</p>}
      {children}
    </div>
  );
}

export default function Settings() {
  const toast = useToast();
  const [params, setParams] = useSearchParams();
  const [state, setState] = useState(null);
  const [error, setError] = useState("");
  const [trello, setTrello] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const load = () => api.integrations().then(setState).catch((e) => setError(e.message));

  useEffect(() => {
    load();
    if (params.get("connected")) toast("Google connected. Align can now send email and create calendar events after you approve.");
    if (params.get("error")) toast("Google didn't connect. Try again.", "rejected");
    if (params.toString()) setParams({}, { replace: true });
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const act = (fn, ok) => async () => { try { await fn(); if (ok) toast(ok); await load(); } catch (e) { toast(e.message, "rejected"); } };
  const connectGoogle = act(async () => { window.location.href = (await api.googleConnect()).url; });
  const saveTrello = act(async () => { await api.trelloConnect(trello); setTrello(null); }, "Trello connected.");
  const deleteAll = act(async () => { await api.deleteData(); setConfirmDelete(false); }, "Your meetings, tasks and connections were deleted.");

  return (
    <div className="max-w-[1120px] mx-auto flex flex-col gap-gutter-lg">
      <PageHeader eyebrow="06 / SETTINGS" title="Connected tools and data" />
      {error && <ErrorBox onRetry={() => { setError(""); load(); }}>{error}</ErrorBox>}
      {!state && !error && <div className="flex justify-center py-12"><Spinner /></div>}
      {state && (
        <Card className="flex flex-col gap-gutter-lg">
          <p className="font-body text-body-md text-on-surface-muted">Until a tool is connected, approved actions are previewed only. Nothing is sent or created.</p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-gutter-md">
            {["Gmail", "Google Calendar"].map((n) => (
              <Integration key={n} name={n} connected={state.google}
                note={!state.google && !state.google_available ? "Google sign-in isn't configured on this server." : n === "Gmail" ? "Sends the recap email." : "Adds due dates as all-day events."}>
                {state.google
                  ? <button type="button" onClick={act(() => api.disconnect("google"), "Google disconnected.")} className="text-left font-label text-label-md text-text-muted hover:text-on-rejected">Disconnect</button>
                  : <button type="button" disabled={!state.google_available} onClick={connectGoogle} className="text-left font-label text-label-md text-primary hover:underline disabled:text-text-muted disabled:no-underline">Connect Google</button>}
              </Integration>
            ))}
            <Integration name="Trello" connected={state.trello} note="Creates one card per approved task.">
              {state.trello
                ? <button type="button" onClick={act(() => api.disconnect("trello"), "Trello disconnected.")} className="text-left font-label text-label-md text-text-muted hover:text-on-rejected">Disconnect</button>
                : trello
                  ? (
                    <form onSubmit={(e) => { e.preventDefault(); saveTrello(); }} className="flex flex-col gap-2">
                      {[["api_key", "API key"], ["token", "Token"], ["list_id", "List ID"]].map(([k, label]) => (
                        <input key={k} required aria-label={label} placeholder={label} type={k === "token" ? "password" : "text"} value={trello[k]} onChange={(e) => setTrello({ ...trello, [k]: e.target.value })} className={field} />
                      ))}
                      <div className="flex gap-2"><Button type="submit" className="!px-3 !py-1.5">Save</Button><Button variant="secondary" className="!px-3 !py-1.5" onClick={() => setTrello(null)}>Cancel</Button></div>
                    </form>
                  )
                  : <button type="button" onClick={() => setTrello({ api_key: "", token: "", list_id: "" })} className="text-left font-label text-label-md text-primary hover:underline">Connect</button>}
            </Integration>
          </div>
          <div className="pt-4 border-t border-border flex flex-wrap items-center justify-between gap-gutter-md">
            <p className="font-body text-body-sm text-text-muted max-w-xl">Tokens are encrypted at rest. Deleting your data removes meetings, transcripts, tasks, saved run state and connections.</p>
            {confirmDelete ? (
              <div className="flex items-center gap-2">
                <span className="font-body text-body-sm">This can't be undone.</span>
                <Button variant="secondary" onClick={() => setConfirmDelete(false)}>Keep my data</Button>
                <Button variant="danger" onClick={deleteAll}>Delete everything</Button>
              </div>
            ) : <Button variant="danger" onClick={() => setConfirmDelete(true)}>Delete my data</Button>}
          </div>
        </Card>
      )}
    </div>
  );
}
