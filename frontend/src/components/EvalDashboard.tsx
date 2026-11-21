import { useEffect, useRef, useState } from "react";
import { formatMetric } from "../lib/metrics";
import { apiError, apiFetch } from "../config/api";

type Metric = "context_precision" | "faithfulness" | "answer_relevancy";
const metrics: Metric[] = ["context_precision", "faithfulness", "answer_relevancy"];
type Case = { case_id: string; question: string; ground_truth: string; generated_answer: string;
  status: string; latency_ms: number } & Record<Metric, number | null>;
type Result = { summary: Record<Metric, number | null>; coverage: Record<Metric, number>;
  total_cases: number; cases: Case[]; benchmark_scope: string };
type Job = { run_id: string; status: string; result: Result | null; error: string | null };


export function EvalDashboard({ collectionId = "default" }: { collectionId?: string }) {
  const [job, setJob] = useState<Job | null>(null);
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const controller = useRef<AbortController | null>(null);
  const active = job?.status === "queued" || job?.status === "running";
  const runId = job?.run_id;
  useEffect(() => () => controller.current?.abort(), []);
  useEffect(() => {
    if (!active || !runId) return;
    let stopped = false;
    let timeout: ReturnType<typeof setTimeout>;
    const abort = new AbortController();
    const poll = async () => {
      try {
        const response = await apiFetch(`/api/evaluation/runs/${runId}`, { signal: abort.signal });
        if (!response.ok) throw new Error(await apiError(response));
        const next = await response.json() as Job;
        if (!stopped) { setJob(next); setError(""); }
      } catch (err) {
        if (!stopped) setError(`Polling failed; server evaluation may still be running. ${err instanceof Error ? err.message : ""}`);
      } finally {
        if (!stopped) timeout = setTimeout(poll, 3000);
      }
    };
    timeout = setTimeout(poll, 1500);
    return () => { stopped = true; clearTimeout(timeout); abort.abort(); };
  }, [active, runId]); // poll a stable job ID, not each response object

  async function submit() {
    setSubmitting(true); setError("");
    controller.current = new AbortController();
    try {
      const response = await apiFetch("/api/evaluation/run", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ collection_id: collectionId }), signal: controller.current.signal });
      if (!response.ok) throw new Error(await apiError(response));
      const data = await response.json();
      setJob({ run_id: data.run_id, status: data.status, result: null, error: null });
    } catch (err) { setError(err instanceof Error ? err.message : "Evaluation failed"); }
    finally { setSubmitting(false); }
  }
  async function download() {
    if (!job) return;
    try {
      const response = await apiFetch(`/api/evaluation/runs/${job.run_id}/artifacts/results.csv`);
      if (!response.ok) throw new Error(await apiError(response));
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement("a"); anchor.href = url; anchor.download = `${job.run_id}.csv`; anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) { setError(err instanceof Error ? err.message : "Download failed"); }
  }
  const result = job?.result;
  return <section className="space-y-6">
    <div className="rounded-2xl bg-white p-6 shadow-soft">
      <h2 className="text-xl font-semibold">Evaluation dashboard</h2>
      <p className="my-3 text-sm text-slate-600">Evaluate against the server&apos;s versioned reference benchmark. Judge scores are estimates, not clinical validation.</p>
      <button onClick={() => void submit()} disabled={submitting || active} className="rounded bg-clinical-600 px-4 py-2 text-white disabled:opacity-50">
        {submitting ? "Submitting…" : active ? "Evaluation running…" : "Run evaluation"}
      </button>
      {job && <p className="mt-3 text-sm">Run: {job.run_id} · {job.status}</p>}
      {(error || job?.error) && <p role="alert" className="mt-3 text-red-700">{error || job?.error}</p>}
      {result && <><p className="mt-3">Benchmark scope: {result.benchmark_scope}</p>
        <button onClick={() => void download()} className="mt-3 underline">Download results CSV</button></>}
    </div>
    <div className="grid gap-4 md:grid-cols-3">{metrics.map(metric => <div key={metric} className="rounded-xl bg-white p-5">
      <h3>{metric.replaceAll("_", " ")}</h3>
      <p className="my-2 text-3xl">{formatMetric(result?.summary[metric])}</p>
      <p className="text-sm">{result ? `${result.coverage[metric]} / ${result.total_cases} cases scored` : "No evaluation yet"}</p>
    </div>)}</div>
    {result && <div className="overflow-auto rounded-xl bg-white p-4"><table className="w-full text-left text-sm">
      <thead><tr>{["Question", "Reference", "Answer", ...metrics, "Latency (ms)"].map(h => <th key={h} className="p-2">{h}</th>)}</tr></thead>
      <tbody>{result.cases.map(row => <tr key={row.case_id} className="border-t">
        <td className="p-2">{row.question}</td><td className="p-2">{row.ground_truth}</td><td className="p-2">{row.generated_answer}</td>
        {metrics.map(metric => <td key={metric} className="p-2">{formatMetric(row[metric])}</td>)}
        <td className="p-2">{row.latency_ms}</td>
      </tr>)}</tbody>
    </table></div>}
  </section>;
}
