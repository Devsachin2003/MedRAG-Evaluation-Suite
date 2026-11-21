export type StreamEvent = { type: string; token?: string; message?: string; sources?: unknown[] };

/** Handles fragmented UTF-8, CRLF and multi-line SSE data. Requires explicit completion. */
export async function consumeStream(response: Response, onEvent: (event: StreamEvent) => void): Promise<void> {
  if (!response.body) throw new Error("Empty stream");
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let complete = false;
  function processFrames() {
    let boundary: number;
    while ((boundary = buffer.indexOf("\n\n")) !== -1) {
      const frame = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const data = frame.split("\n").filter(line => line.startsWith("data:"))
        .map(line => line.slice(5).trimStart()).join("\n");
      if (!data) continue;
      const event: StreamEvent = JSON.parse(data);
      if (event.type === "error") throw new Error(event.message || "Generation failed");
      if (event.type === "done") complete = true;
      onEvent(event);
    }
  }
  try {
    while (!complete) {
      const { done, value } = await reader.read();
      buffer += decoder.decode(value, { stream: !done });
      // Normalize complete CRLF pairs; retain a trailing CR until the next chunk.
      buffer = buffer.replace(/\r\n/g, "\n");
      processFrames();
      if (done) break;
    }
    if (!complete) throw new Error("Connection ended before the answer completed. Please retry.");
  } finally {
    await reader.cancel().catch(() => undefined);
    reader.releaseLock();
  }
}
