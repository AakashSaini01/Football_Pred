import { useEffect, useState } from "react";
import { supabase, configured } from "./supabaseClient";
import { apiGet } from "./api";
import Login from "./pages/Login";

function Home({ session }) {
  const [me, setMe] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiGet("/api/me").then(setMe).catch((e) => setError(e.message));
  }, []);

  return (
    <main style={{ maxWidth: 560, margin: "10vh auto", padding: 16, fontFamily: "system-ui" }}>
      <h1>Football Predictor</h1>
      <p>Signed in as {session.user.email}</p>
      <p>
        Backend check:{" "}
        {error ? `failed (${error})` : me ? "your session is accepted by the Flask API" : "checking..."}
      </p>
      <p>Phase 1 complete. Pages arrive in Phase 5.</p>
      <button onClick={() => supabase.auth.signOut()}>Sign out</button>
    </main>
  );
}

export default function App() {
  const [session, setSession] = useState(undefined);

  useEffect(() => {
    supabase.auth.getSession().then(({ data }) => setSession(data.session));
    const { data } = supabase.auth.onAuthStateChange((_event, s) => setSession(s));
    return () => data.subscription.unsubscribe();
  }, []);

  if (!configured) {
    return <p style={{ padding: 16 }}>Missing VITE_SUPABASE_URL or VITE_SUPABASE_ANON_KEY in .env</p>;
  }
  if (session === undefined) return <p style={{ padding: 16 }}>Loading...</p>;
  return session ? <Home session={session} /> : <Login />;
}
