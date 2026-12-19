import { createClient } from "@supabase/supabase-js";

// The anon key is public by design. Row Level Security blocks all direct
// table access, so this client is only used for login and sessions.
export const supabase = createClient(
  import.meta.env.VITE_SUPABASE_URL ?? "",
  import.meta.env.VITE_SUPABASE_ANON_KEY ?? ""
);

export const configured = Boolean(
  import.meta.env.VITE_SUPABASE_URL && import.meta.env.VITE_SUPABASE_ANON_KEY
);
