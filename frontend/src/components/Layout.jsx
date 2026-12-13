import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../lib/auth";
import { demoMode } from "../lib/supabase";
import { Icon } from "./ui";

export const Logo = () => (
  <svg width="34" height="34" viewBox="0 0 32 32" fill="none" aria-hidden="true" className="shrink-0">
    <defs>
      <linearGradient id="g1" x1="5" y1="24" x2="27" y2="8" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#38BDF8" /><stop offset="45%" stopColor="#4F46E5" /><stop offset="100%" stopColor="#E879F9" />
      </linearGradient>
      <linearGradient id="g2" x1="8" y1="10" x2="24" y2="22" gradientUnits="userSpaceOnUse">
        <stop offset="0%" stopColor="#7C3AED" /><stop offset="100%" stopColor="#FB7185" />
      </linearGradient>
    </defs>
    <g transform="rotate(14 16 16)">
      <line x1="16" y1="4" x2="16" y2="28" stroke="#FBBF24" strokeWidth="2.75" strokeLinecap="round" opacity="0.92" />
      <line x1="5" y1="23.5" x2="27" y2="8.5" stroke="url(#g1)" strokeWidth="2.75" strokeLinecap="round" opacity="0.88" />
      <line x1="8.5" y1="10" x2="23.5" y2="22" stroke="url(#g2)" strokeWidth="2.75" strokeLinecap="round" opacity="0.88" />
    </g>
  </svg>
);

const NAV = [["/new", "New Meeting"], ["/history", "History"], ["/settings", "Settings"], ["/metrics", "Metrics"]];

export default function Layout() {
  const { user, signOut } = useAuth();
  const nav = useNavigate();
  const initials = (user?.name || "?").slice(0, 2).toUpperCase();
  return (
    <div className="min-h-screen align-canvas-bg flex flex-col">
      <header className="sticky top-0 z-50 h-16 bg-surface-muted/90 border-b border-border">
        <div className="max-w-[1360px] mx-auto h-full px-6 flex items-center justify-between gap-gutter-md">
          <NavLink to="/new" className="flex items-center gap-2.5 shrink-0 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
            <Logo /><span className="font-title text-title-lg tracking-tight">Align</span>
          </NavLink>
          <nav aria-label="Main" className="flex items-center gap-4 sm:gap-6">
            {NAV.map(([to, label]) => (
              <NavLink key={to} to={to} className={({ isActive }) =>
                `font-label text-label-md whitespace-nowrap transition-colors duration-state-change hover:text-primary ${isActive ? "text-on-surface" : "text-on-surface-muted"}`}>
                {label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-2 shrink-0">
            <div className="inline-flex items-center gap-2 pl-1.5 pr-3 py-1 rounded-full border border-border bg-surface" title={user?.email}>
              <span className="w-6 h-6 rounded-full bg-primary-soft text-on-primary-soft font-label text-label-md flex items-center justify-center">{initials}</span>
              <span className="font-label text-label-md hidden md:inline">{demoMode ? "Demo" : user?.name}</span>
            </div>
            {!demoMode && (
              <button type="button" aria-label="Sign out" onClick={() => signOut().then(() => nav("/signin"))}
                className="p-1.5 rounded text-text-muted hover:text-on-surface hover:bg-surface-subtle">
                <Icon name="logout" className="text-[18px]" />
              </button>
            )}
          </div>
        </div>
      </header>
      <main className="flex-1 px-6 pt-12 pb-24"><Outlet /></main>
    </div>
  );
}
