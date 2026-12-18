import { NextRequest } from "next/server";

const backend = process.env.BACKEND_URL || "http://127.0.0.1:8000";

export const dynamic = "force-dynamic";
export const runtime = "nodejs";

/**
 * Stream authenticated refresh signals from the API without buffering or
 * compression. No workspace data crosses this bridge: clients only reload
 * their own permission-checked projections after receiving a signal.
 */
export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  const upstreamUrl = new URL(`/api/${path.map(encodeURIComponent).join("/")}`, backend);
  upstreamUrl.search = new URL(request.url).search;
  const upstreamAbort = new AbortController();
  const abort = () => upstreamAbort.abort();
  if (request.signal.aborted) abort();
  else request.signal.addEventListener("abort", abort, { once: true });
  try {
    const upstream = await fetch(upstreamUrl, {
      method: "GET",
      headers: {
        cookie: request.headers.get("cookie") || "",
        accept: "text/event-stream",
      },
      cache: "no-store",
      signal: upstreamAbort.signal,
    });
    if (!upstream.ok || !upstream.body) {
      request.signal.removeEventListener("abort", abort);
      const contentType = upstream.headers.get("content-type") || "application/json";
      return new Response(upstream.body, {
        status: upstream.status,
        headers: { "Content-Type": contentType, "Cache-Control": "private, no-store" },
      });
    }
    let closed = false;
    const reader = upstream.body.getReader();
    const body = new ReadableStream<Uint8Array>({
      async pull(controller) {
        try {
          const { done, value } = await reader.read();
          if (done) {
            controller.close();
            request.signal.removeEventListener("abort", abort);
          } else {
            controller.enqueue(value);
          }
        } catch (error) {
          request.signal.removeEventListener("abort", abort);
          if (upstreamAbort.signal.aborted) controller.close();
          else controller.error(error);
        }
      },
      cancel() {
        if (closed) return;
        closed = true;
        request.signal.removeEventListener("abort", abort);
        upstreamAbort.abort();
        void reader.cancel().catch(() => {});
      },
    });
    return new Response(body, {
      status: 200,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "private, no-store, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  } catch {
    request.signal.removeEventListener("abort", abort);
    if (request.signal.aborted || upstreamAbort.signal.aborted) {
      return new Response(null, { status: 499 });
    }
    return new Response(JSON.stringify({ detail: "Live updates are unavailable." }), {
      status: 502,
      headers: { "Content-Type": "application/json", "Cache-Control": "private, no-store" },
    });
  }
}
