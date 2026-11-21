import { useState } from "react";
import { Collections } from "./components/Collections";
import { Chat } from "./components/Chat";
import { DocumentIngestion } from "./components/DocumentIngestion";
import { EvalDashboard } from "./components/EvalDashboard";

import { setAccessToken } from "./config/api";

type Tab = "ingest" | "chat" | "eval";

const tabs: { id: Tab; label: string; description: string }[] = [
  { id: "ingest", label: "Document Ingestion", description: "Upload PDFs & text into the vector index" },
  { id: "chat", label: "RAG Chat", description: "Query your corpus with grounded answers" },
  { id: "eval", label: "Evaluation", description: "Pipeline metrics & regression tests" },
];

export default function App() {
  const [collectionId, setCollectionId] = useState("default");
  const [token, setToken] = useState("");
  const [connected, setConnected] = useState(false);
  const [tab, setTab] = useState<Tab>("ingest");

  return (
    <div className="min-h-screen bg-gradient-to-br from-clinical-50 via-white to-slate-50">
      <header className="border-b border-slate-200/80 bg-white/70 backdrop-blur-md sticky top-0 z-10 shadow-soft">
        <div className="mx-auto max-w-6xl px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <p className="font-display text-xs font-semibold uppercase tracking-widest text-clinical-600">
                Prototype
              </p>
              <h1 className="font-display text-2xl font-bold tracking-tight text-ink-900 sm:text-3xl">
                MedRAG Evaluation Suite
              </h1>
              <p className="mt-1 max-w-xl text-sm text-slate-600">
                Medical document ingestion, retrieval-augmented Q&amp;A, and strict evaluation for demos.
              </p>
            </div>
            <nav className="flex flex-wrap gap-2" aria-label="Primary">
              {tabs.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setTab(t.id)}
                  className={`rounded-xl px-4 py-2 text-sm font-medium transition-all ${
                    tab === t.id
                      ? "bg-clinical-600 text-white shadow-md shadow-clinical-600/25"
                      : "bg-white text-slate-700 ring-1 ring-slate-200 hover:bg-slate-50"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </nav>
          </div>
          <p className="mt-3 hidden text-xs text-slate-500 sm:block">{tabs.find((x) => x.id === tab)?.description}</p>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-8 sm:px-6 lg:px-8">
        {import.meta.env.VITE_OFFLINE_DEMO === "true" && <p role="status" className="mb-4 rounded border border-amber-400 bg-amber-50 p-4 text-amber-950">Offline verification demo: deterministic test embeddings, extracted-text replies, and no quality scores. No live LLM calls or clinical validation.</p>}
        <form onSubmit={e => { e.preventDefault(); setAccessToken(token); setConnected(true); setToken(""); }} className="mb-6 flex flex-wrap items-center gap-3 rounded-xl bg-white p-4">
          <label htmlFor="access-token">Team access token</label>
          <input id="access-token" type="password" autoComplete="off" value={token} onChange={e => setToken(e.target.value)} className="rounded border p-2" />
          <button type="submit" className="rounded bg-clinical-600 px-3 py-2 text-white">Use token</button>
          {connected && <span className="text-sm">Token set for this session.</span>}
          <button type="button" onClick={() => { setAccessToken(""); setConnected(false); }} className="text-sm">Clear token</button>
        </form>
        <Collections selected={collectionId} onSelect={setCollectionId} />
        {tab === "ingest" && <DocumentIngestion key={collectionId} collectionId={collectionId} />}
        {tab === "chat" && <Chat key={collectionId} collectionId={collectionId} />}
        {tab === "eval" && <EvalDashboard key={collectionId} collectionId={collectionId} />}
      </main>

      <footer className="border-t border-slate-200/80 bg-white/50 py-6 text-center text-xs text-slate-500">
        Interview demo build — not for clinical use.
      </footer>
    </div>
  );
}
