import { createContext, useCallback, useContext, useState } from "react";

export const Icon = ({ name, className = "" }) => (
  <span className={`material-symbols-outlined ${className}`} aria-hidden="true">{name}</span>
);

const BTN = "inline-flex items-center justify-center gap-gutter-sm rounded font-label text-label-lg transition-colors duration-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2 disabled:cursor-not-allowed";
const VARIANTS = {
  primary: "px-5 py-2.5 bg-primary text-on-primary hover:bg-on-primary-soft disabled:bg-surface-subtle disabled:text-on-surface-muted disabled:border disabled:border-border disabled:opacity-75",
  secondary: "px-4 py-2 border border-border bg-surface text-on-surface-muted hover:bg-surface-muted hover:text-on-surface disabled:opacity-60",
  danger: "px-4 py-2 border border-on-rejected/30 bg-surface text-on-rejected hover:bg-rejected",
  ghost: "px-3 py-1.5 text-primary hover:text-on-primary-soft",
};
export const Button = ({ variant = "primary", className = "", ...p }) => (
  <button type="button" className={`${BTN} ${VARIANTS[variant]} ${className}`} {...p} />
);

const TONES = {
  verified: "bg-verified text-on-verified", warning: "bg-warning text-on-warning", rejected: "bg-rejected text-on-rejected",
  pending: "bg-pending text-on-pending", primary: "bg-primary-soft text-on-primary-soft",
};
export const Badge = ({ tone = "pending", icon, children }) => (
  <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full font-label text-label-md whitespace-nowrap ${TONES[tone]}`}>
    {icon && <Icon name={icon} className="text-[14px]" />}{children}
  </span>
);

export const Card = ({ className = "", children, ...p }) => (
  <article className={`bg-surface border border-border rounded-md p-card-pad card-ambient ${className}`} {...p}>{children}</article>
);

export const PageHeader = ({ eyebrow, title, children }) => (
  <div className="flex flex-wrap items-end justify-between gap-gutter-md">
    <div className="flex flex-col gap-1">
      {eyebrow && <span className="font-mono text-mono-eyebrow uppercase text-on-surface-muted">{eyebrow}</span>}
      <h1 className="font-headline text-headline-lg text-on-surface">{title}</h1>
    </div>
    {children}
  </div>
);

export const Spinner = ({ className = "" }) => (
  <span className={`inline-block w-4 h-4 rounded-full border-2 border-primary border-t-transparent animate-spin ${className}`} role="status" aria-label="Loading" />
);

export const EmptyState = ({ icon = "inbox", title, children }) => (
  <div className="flex flex-col items-center gap-gutter-sm text-center py-12">
    <Icon name={icon} className="text-[32px] text-text-muted" />
    <h2 className="font-title text-title-md text-on-surface">{title}</h2>
    <p className="font-body text-body-md text-on-surface-muted max-w-md">{children}</p>
  </div>
);

export const ErrorBox = ({ children, onRetry }) => (
  <div role="alert" className="flex items-start gap-3 p-4 rounded border border-on-rejected/25 bg-rejected">
    <Icon name="error" className="text-[18px] text-on-rejected mt-0.5" />
    <p className="flex-1 font-body text-body-md text-on-surface">{children}</p>
    {onRetry && <Button variant="danger" onClick={onRetry}>Try again</Button>}
  </div>
);

const ToastCtx = createContext(() => {});
export const useToast = () => useContext(ToastCtx);
export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const push = useCallback((message, tone = "verified") => {
    const id = Math.random().toString(36).slice(2);
    setToasts((t) => [...t, { id, message, tone }]);
    setTimeout(() => setToasts((t) => t.filter((x) => x.id !== id)), 4500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-6 right-6 z-[60] flex flex-col gap-2" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`px-4 py-3 rounded border border-border shadow-sm font-label text-label-lg ${TONES[t.tone]}`}>{t.message}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}

export const confidenceTone = (c) => (c >= 0.75 ? "bg-on-verified" : "bg-on-warning");
export const ConfidenceBar = ({ value }) => (
  <div className="flex items-center gap-2">
    <div className="w-14 h-1.5 rounded-full bg-surface-subtle overflow-hidden">
      <div className={`h-full rounded-full ${confidenceTone(value)}`} style={{ width: `${Math.round(value * 100)}%` }} />
    </div>
    <span className="font-body text-body-sm text-on-surface tabular-nums">{Math.round(value * 100)}%</span>
  </div>
);

export const fmtDate = (iso) => {
  if (!iso) return "";
  const d = new Date(iso + (iso.length === 10 ? "T00:00:00" : ""));
  return isNaN(d) ? iso : d.toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
};
