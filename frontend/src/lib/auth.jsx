import { createContext, useContext, useEffect, useState } from "react";
import { demoMode, supabase } from "./supabase";

const AuthCtx = createContext(null);
export const useAuth = () => useContext(AuthCtx);

let currentToken = null;
export const getToken = () => currentToken;

export function AuthProvider({ children }) {
  const [session, setSession] = useState(null);
  const [ready, setReady] = useState(demoMode);

  useEffect(() => {
    if (demoMode) return;
    supabase.auth.getSession().then(({ data }) => {
      currentToken = data.session?.access_token ?? null;
      setSession(data.session);
      setReady(true);
    });
    const { data: sub } = supabase.auth.onAuthStateChange((_e, s) => {
      currentToken = s?.access_token ?? null;
      setSession(s);
    });
    return () => sub.subscription.unsubscribe();
  }, []);

  const email = demoMode ? "demo@align.local" : session?.user?.email ?? "";
  const user = demoMode || session ? { email, name: email.split("@")[0] } : null;
  const signOut = () => (demoMode ? Promise.resolve() : supabase.auth.signOut());
  return <AuthCtx.Provider value={{ user, ready, signOut }}>{children}</AuthCtx.Provider>;
}
