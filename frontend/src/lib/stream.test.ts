import { describe, expect, it } from "vitest";
import { consumeStream, type StreamEvent } from "./stream";
function response(text: string, fragment = 1) {
  const encoded = new TextEncoder().encode(text);
  return new Response(new ReadableStream({ start(controller) {
    for (let i = 0; i < encoded.length; i += fragment) controller.enqueue(encoded.slice(i, i + fragment));
    controller.close();
  } }));
}
describe("SSE integrity", () => {
  it("handles split UTF-8 and CRLF", async () => {
    const events: StreamEvent[] = [];
    await consumeStream(response('data: {"type":"token","token":"café"}\r\n\r\ndata: {"type":"done"}\r\n\r\n'), e => events.push(e));
    expect(events[0].token).toBe("café");
    expect(events[1].type).toBe("done");
  });
  it("rejects truncated answers", async () => {
    await expect(consumeStream(response('data: {"type":"token","token":"partial"}\n\n'), () => {})).rejects.toThrow("before the answer completed");
  });
  it("surfaces server errors", async () => {
    await expect(consumeStream(response('data: {"type":"error","message":"retry later"}\n\n'), () => {})).rejects.toThrow("retry later");
  });
});
