import { useState } from "react";
import { apiError, apiFetch } from "../config/api";

type Collection = { id: string; chunks: number; config_version: string;
  config: { chunk_size: number; chunk_overlap: number } };
type Document = { document_id: string; filename: string; chunks: number };

export function Collections({ selected, onSelect }: { selected: string; onSelect: (id: string) => void }) {
  const [collections, setCollections] = useState<Collection[]>([]);
  const [documents, setDocuments] = useState<Document[]>([]);
  const [name, setName] = useState("");
  const [size, setSize] = useState(900);
  const [overlap, setOverlap] = useState(120);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function checked(path: string, init?: RequestInit) {
    const response = await apiFetch(path, init);
    if (!response.ok) throw new Error(await apiError(response));
    return response.json();
  }
  async function load(id: string) {
    const [groups, docs] = await Promise.all([
      checked("/api/collections"), checked(`/api/collections/${encodeURIComponent(id)}/documents`),
    ]);
    setCollections(groups.collections); setDocuments(docs.documents);
  }
  async function perform(action: () => Promise<void>) {
    setBusy(true); setError("");
    try { await action(); } catch (err) { setError(err instanceof Error ? err.message : "Collection operation failed"); }
    finally { setBusy(false); }
  }
  const current = collections.find(c => c.id === selected);
  return <section className="mb-6 rounded-xl bg-white p-4 shadow-soft" aria-label="Document collections">
    <h2 className="font-semibold">Document collections</h2>
    <p className="my-2 text-sm">Upload, chat and evaluation use the selected collection. Collections are shared by your team.</p>
    <div className="flex flex-wrap items-center gap-3">
      <label htmlFor="collection">Selected collection</label>
      <select id="collection" value={selected} disabled={busy} className="rounded border p-2" onChange={e => {
        const id = e.target.value; onSelect(id); setDocuments([]); void perform(() => load(id));
      }}>
        {!collections.some(c => c.id === selected) && <option value={selected}>{selected}</option>}
        {collections.map(c => <option key={c.id} value={c.id}>{c.id}</option>)}
      </select>
      <button disabled={busy} onClick={() => void perform(() => load(selected))} className="underline">{busy ? "Working…" : "Refresh collections and documents"}</button>
    </div>
    {current && <p className="my-2 text-sm">{current.chunks} chunks · size {current.config.chunk_size} · overlap {current.config.chunk_overlap} · config {current.config_version.slice(0, 12)}</p>}
    <details className="mt-3"><summary>Create collection</summary>
      <form className="mt-3 flex flex-wrap items-end gap-3" onSubmit={e => { e.preventDefault(); void perform(async () => {
        await checked("/api/collections", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: name, config: { chunk_size: size, chunk_overlap: overlap } }) });
        onSelect(name); setDocuments([]); await load(name); setName("");
      }); }}>
        <label>Name<input required pattern="[a-z][a-z0-9_-]{0,47}" value={name} onChange={e => setName(e.target.value)} className="block rounded border p-2" /></label>
        <label>Chunk size<input type="number" min={64} max={8000} required value={size} onChange={e => setSize(Number(e.target.value))} className="block w-28 rounded border p-2" /></label>
        <label>Overlap<input type="number" min={0} max={Math.min(4000, size - 1)} required value={overlap} onChange={e => setOverlap(Number(e.target.value))} className="block w-28 rounded border p-2" /></label>
        <button disabled={busy} className="rounded bg-clinical-600 px-3 py-2 text-white">Create</button>
      </form>
      <p className="mt-2 text-sm">Chunking settings are fixed after creation. Create another collection to compare different settings.</p>
    </details>
    {error && <p role="alert" className="mt-3 text-red-700">{error}</p>}
    {documents.length > 0 && <ul className="mt-3 divide-y">{documents.map(doc => <li key={doc.document_id} className="flex flex-wrap items-center gap-3 py-3">
      <span>{doc.filename} · {doc.chunks} chunks</span>
      <label className="text-sm">Replace file<input type="file" accept=".pdf,.txt,.md,.text" disabled={busy} onChange={e => {
        const file = e.target.files?.[0]; e.target.value = "";
        if (!file) return;
        void perform(async () => { const form = new FormData(); form.append("file", file);
          await checked(`/api/collections/${encodeURIComponent(selected)}/documents/${doc.document_id}`, { method: "PUT", body: form }); await load(selected); });
      }} /></label>
      <button disabled={busy} className="text-red-700 underline" onClick={() => {
        if (!window.confirm(`Remove ${doc.filename} from ${selected}?`)) return;
        void perform(async () => { await checked(`/api/collections/${encodeURIComponent(selected)}/documents/${doc.document_id}`, { method: "DELETE" }); await load(selected); });
      }}>Delete</button>
    </li>)}</ul>}
    <p className="mt-2 text-xs text-slate-500">Refresh after uploading to see the current document list. Changing collections clears the displayed chat and evaluation; server jobs continue.</p>
  </section>;
}
