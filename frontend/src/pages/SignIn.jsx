import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { Logo } from "../components/Layout";
import { Button, Card, ErrorBox, Icon } from "../components/ui";
import { useAuth } from "../lib/auth";
import { demoMode, supabase } from "../lib/supabase";

export default function SignIn() {
  const { user, ready } = useAuth();
  const nav = useNavigate();
  const from = useLocation().state?.from || "/new";
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");

  if (ready && user) return <Navigate to={from} replace />;

  const google = async () => {
    const { error } = await supabase.auth.signInWithOAuth({ provider: "google", options: { redirectTo: window.location.origin + from } });
    if (error) setError(error.message);
  };
  const magic = async (e) => {
    e.preventDefault();
    setError("");
    const { error } = await supabase.auth.signInWithOtp({ email, options: { emailRedirectTo: window.location.origin + from } });
    error ? setError(error.message) : setSent(true);
  };

  return (
    <div className="min-h-screen align-canvas-bg flex items-center justify-center px-6">
      <Card className="w-full max-w-md flex flex-col gap-gutter-lg">
        <div className="flex items-center gap-2.5"><Logo /><span className="font-title text-title-lg">Align</span></div>
        <div className="flex flex-col gap-1">
          <h1 className="font-headline text-headline-md">Sign in</h1>
          <p className="font-body text-body-md text-on-surface-muted">Turn meeting transcripts into verified tasks and follow-ups.</p>
        </div>
        {error && <ErrorBox>{error}</ErrorBox>}
        {demoMode ? (
          <>
            <p className="font-body text-body-sm text-on-surface-muted">Supabase isn't configured, so Align is running in local demo mode with no sign-in.</p>
            <Button onClick={() => nav(from)}>Open the workspace</Button>
          </>
        ) : sent ? (
          <p className="font-body text-body-md text-on-surface">Check {email} for your sign-in link.</p>
        ) : (
          <>
            <Button variant="secondary" onClick={google}><Icon name="login" className="text-[18px]" />Continue with Google</Button>
            <form onSubmit={magic} className="flex flex-col gap-gutter-sm">
              <label className="flex flex-col gap-1.5">
                <span className="font-label text-label-md text-on-surface-muted">Email</span>
                <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
                  className="w-full px-3 py-2 rounded border border-border bg-surface font-body text-body-md focus:border-primary focus:ring-1 focus:ring-primary focus:outline-none" />
              </label>
              <Button type="submit" disabled={!email}>Email me a sign-in link</Button>
            </form>
          </>
        )}
      </Card>
    </div>
  );
}
