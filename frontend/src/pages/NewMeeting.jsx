import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Card, ErrorBox, Icon, PageHeader, Spinner } from "../components/ui";
import { api } from "../lib/api";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
const ACCEPT = ".txt,.vtt,.srt,.mp3,.wav,.m4a,.mp4,.ogg,.webm,.flac";
const isAudio = (f) => /\.(mp3|wav|m4a|mp4|ogg|webm|flac)$/i.test(f?.name || "");
const kb = (n) => (n < 1024 * 1024 ? `${Math.max(1, Math.round(n / 1024))} KB` : `${(n / 1024 / 1024).toFixed(1)} MB`);
const field = "w-full px-3 py-2 rounded border border-border bg-surface text-on-surface font-body text-body-md focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none";

export default function NewMeeting() {
  const nav = useNavigate();
  const input = useRef(null);
  const [file, setFile] = useState(null);
  const [text, setText] = useState("");
  const [title, setTitle] = useState("");
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [emails, setEmails] = useState([]);
  const [draft, setDraft] = useState("");
  const [drag, setDrag] = useState(false);
  const [preview, setPreview] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  // Preview the parsed transcript (speakers, length, first lines) as soon as there is something to parse.
  useEffect(() => {
    if (!file && !text.trim()) return setPreview(null);
    if (isAudio(file)) return setPreview({ audio: true });
    const t = setTimeout(async () => {
      const f = new FormData();
      file ? f.append("file", file) : f.append("transcript", text);
      try { setPreview(await api.preview(f)); } catch { setPreview(null); }
    }, 400);
    return () => clearTimeout(t);
  }, [file, text]);

  const pick = (f) => {
    if (!f) return;
    if (f.size > 25 * 1024 * 1024) return setError("That file is larger than 25 MB. Upload a smaller file or paste the text.");
    setError(""); setFile(f); setText("");
    if (!title) setTitle(f.name.replace(/\.[^.]+$/, "").replace(/[_-]+/g, " "));
  };
  const addEmail = () => {
    const v = draft.trim().replace(/,$/, "");
    if (!v) return;
    if (!EMAIL.test(v)) return setError(`"${v}" isn't a valid email address.`);
    setError(""); setEmails((e) => (e.includes(v) ? e : [...e, v])); setDraft("");
  };

  const canRun = (file || text.trim()) && !busy;
  const submit = async () => {
    setBusy(true); setError("");
    const f = new FormData();
    f.append("title", title || "Untitled meeting");
    f.append("meeting_date", date);
    f.append("attendees", JSON.stringify(emails));
    file ? f.append("file", file) : f.append("transcript", text);
    try {
      const r = await api.createMeeting(f);
      nav(`/runs/${r.run_id}`);
    } catch (e) { setError(e.message); setBusy(false); }
  };

  return (
    <div className="max-w-[960px] mx-auto flex flex-col gap-gutter-md">
      <PageHeader eyebrow="01 / NEW MEETING" title="Upload or paste transcript" />
      <Card className="flex flex-col gap-gutter-lg">
        <div
          onDragOver={(e) => { e.preventDefault(); setDrag(true); }} onDragLeave={() => setDrag(false)}
          onDrop={(e) => { e.preventDefault(); setDrag(false); pick(e.dataTransfer.files?.[0]); }}
          className={`border border-dashed rounded-md p-6 flex flex-col items-center gap-gutter-sm text-center transition-colors duration-state-change ${drag ? "border-primary bg-primary-soft" : "border-border-strong bg-surface-muted"}`}>
          <Icon name="upload_file" className="text-[28px] text-primary" />
          <p className="font-body text-body-md">
            Drop a <span className="font-mono text-mono-sm">.vtt</span>, <span className="font-mono text-mono-sm">.srt</span>, or <span className="font-mono text-mono-sm">.txt</span> transcript here, or{" "}
            <button type="button" onClick={() => input.current.click()} className="text-primary hover:underline">browse files</button>
          </p>
          <input ref={input} type="file" accept={ACCEPT} hidden onChange={(e) => pick(e.target.files?.[0])} />
          {file && (
            <div className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-surface border border-border font-label text-label-md">
              <Icon name="description" className="text-[16px] text-primary" />
              <span>{file.name} ({kb(file.size)})</span>
              <button type="button" aria-label={`Remove ${file.name}`} onClick={() => setFile(null)} className="text-on-surface-muted hover:text-on-rejected">
                <Icon name="close" className="text-[15px]" />
              </button>
            </div>
          )}
        </div>

        {!file && (
          <label className="flex flex-col gap-1.5">
            <span className="font-label text-label-md text-on-surface-muted">Or paste the transcript</span>
            <textarea rows={5} value={text} onChange={(e) => setText(e.target.value)} placeholder={"[00:04] Sarah Chen: Let's lock the spec by Friday.\n[00:08] Alex Rivera: I'll send the prototypes by Tuesday."}
              className={`${field} font-mono text-mono-sm`} />
          </label>
        )}

        {preview && (
          <div className="flex flex-col gap-1.5">
            <div className="flex items-center justify-between">
              <span className="font-label text-label-md text-on-surface-muted">Transcript preview</span>
              {!preview.audio && <span className="font-mono text-mono-sm text-text-muted tabular-nums">{[preview.duration, `${preview.speakers.length} speakers`, `${preview.count} lines`].filter(Boolean).join(" · ")}</span>}
            </div>
            <div className="p-4 rounded border border-border bg-surface-muted font-body text-body-sm text-on-surface-muted leading-relaxed max-h-36 overflow-y-auto flex flex-col gap-1.5">
              {preview.audio ? <p>Audio will be transcribed when you analyze it. Audio has no speaker names, so owners will need your review.</p>
                : preview.turns.slice(0, 6).map((t) => (
                  <p key={t.i}><span className="font-mono text-mono-sm text-text-muted tabular-nums">[{t.ts || "--:--"}]</span> <strong className="text-on-surface font-medium">{t.speaker}:</strong> {t.text}</p>
                ))}
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-12 gap-gutter-md items-end pt-2 border-t border-border">
          <label className="md:col-span-4 flex flex-col gap-1.5">
            <span className="font-label text-label-md text-on-surface-muted">Meeting title</span>
            <input className={field} value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Q4 Product Roadmap Sync" />
          </label>
          <div className="md:col-span-4 flex flex-col gap-1.5">
            <span className="font-label text-label-md text-on-surface-muted">Attendee emails</span>
            <div className="flex flex-wrap items-center gap-1.5 px-2.5 py-1.5 rounded border border-border bg-surface min-h-[40px] focus-within:border-primary focus-within:ring-1 focus-within:ring-primary">
              {emails.map((e) => (
                <span key={e} className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-surface-subtle font-body text-body-sm">
                  {e}<button type="button" aria-label={`Remove ${e}`} onClick={() => setEmails(emails.filter((x) => x !== e))} className="text-on-surface-muted hover:text-on-surface">×</button>
                </span>
              ))}
              <input value={draft} onChange={(e) => setDraft(e.target.value)} onBlur={addEmail} aria-label="Add attendee email" placeholder="+ Add attendee..."
                onKeyDown={(e) => { if (e.key === "Enter" || e.key === ",") { e.preventDefault(); addEmail(); } }}
                className="flex-1 min-w-[110px] border-0 p-0 text-body-sm placeholder:text-text-muted focus:ring-0 bg-transparent" />
            </div>
          </div>
          <label className="md:col-span-2 flex flex-col gap-1.5">
            <span className="font-label text-label-md text-on-surface-muted">Date</span>
            <input type="date" className={`${field} tabular-nums`} value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <div className="md:col-span-2">
            <Button className="w-full whitespace-nowrap" disabled={!canRun} onClick={submit}>{busy ? <Spinner /> : "Analyze meeting"}</Button>
          </div>
        </div>
        <p className="font-body text-body-sm text-text-muted -mt-2">The date turns phrases like "by Tuesday" into real due dates. Attendee emails are used only for the recap.</p>
        {error && <ErrorBox>{error}</ErrorBox>}
      </Card>
    </div>
  );
}
