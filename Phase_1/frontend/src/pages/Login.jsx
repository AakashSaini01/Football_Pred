import { useState } from "react";
import { supabase } from "../supabaseClient";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mode, setMode] = useState("signin");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e) {
    e.preventDefault();
    setBusy(true);
    setMessage("");
    const { error } =
      mode === "signin"
        ? await supabase.auth.signInWithPassword({ email, password })
        : await supabase.auth.signUp({ email, password });
    setBusy(false);
    if (error) setMessage(error.message);
    else if (mode === "signup") setMessage("Check your email to confirm your account, then sign in.");
  }

  return (
    <main style={{ maxWidth: 360, margin: "10vh auto", padding: 16, fontFamily: "system-ui" }}>
      <h1>Football Predictor</h1>
      <p>Please {mode === "signin" ? "sign in" : "create an account"} to continue.</p>
      <form onSubmit={submit} style={{ display: "grid", gap: 12 }}>
        <input type="email" required placeholder="Email" value={email}
               onChange={(e) => setEmail(e.target.value)} />
        <input type="password" required minLength={8} placeholder="Password (8+ characters)"
               value={password} onChange={(e) => setPassword(e.target.value)} />
        <button disabled={busy}>{busy ? "Please wait..." : mode === "signin" ? "Sign in" : "Sign up"}</button>
      </form>
      {message && <p role="alert">{message}</p>}
      <button onClick={() => setMode(mode === "signin" ? "signup" : "signin")}
              style={{ marginTop: 12, background: "none", border: 0, textDecoration: "underline", cursor: "pointer" }}>
        {mode === "signin" ? "Need an account? Sign up" : "Have an account? Sign in"}
      </button>
    </main>
  );
}
