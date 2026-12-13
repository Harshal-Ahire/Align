import { createClient } from "@supabase/supabase-js";

const url = import.meta.env.VITE_SUPABASE_URL;
const key = import.meta.env.VITE_SUPABASE_ANON_KEY;

// No keys configured -> local demo mode (the API runs with AUTH_DISABLED).
export const supabase = url && key ? createClient(url, key) : null;
export const demoMode = !supabase;
