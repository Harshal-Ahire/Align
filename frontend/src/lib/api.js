import { getToken } from "./auth";

export const API = import.meta.env.VITE_API_URL || "http://localhost:8000";

export class ApiError extends Error {}

async function request(path, opts = {}) {
  const headers = { ...(opts.headers || {}) };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let res;
  try {
    res = await fetch(API + path, { ...opts, headers });
  } catch {
    throw new ApiError("Can't reach the Align server. Check that the API is running.");
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status}).`;
    try {
      const body = await res.json();
      if (typeof body.detail === "string") msg = body.detail;
      else if (Array.isArray(body.detail)) msg = body.detail.map((d) => d.msg).join("; ");
    } catch { /* keep default */ }
    throw new ApiError(msg);
  }
  return res.status === 204 ? null : res.json();
}

const json = (body) => ({ headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const api = {
  health: () => request("/health"),
  preview: (form) => request("/preview", { method: "POST", body: form }),
  createMeeting: (form) => request("/meetings", { method: "POST", body: form }),
  run: (id) => request(`/runs/${id}`),
  approve: (id, body) => request(`/runs/${id}/approve`, { method: "POST", ...json(body) }),
  draft: (id, tone) => request(`/runs/${id}/draft?tone=${tone}`, { method: "POST" }),
  cancel: (id) => request(`/runs/${id}/cancel`, { method: "POST" }),
  retry: (id, kind) => request(`/runs/${id}/retry/${kind}`, { method: "POST" }),
  meetings: () => request("/meetings"),
  setDone: (itemId, done) => request(`/items/${itemId}/done?done=${done}`, { method: "POST" }),
  integrations: () => request("/integrations"),
  googleConnect: () => request("/integrations/google/connect"),
  trelloConnect: (body) => request("/integrations/trello", { method: "POST", ...json(body) }),
  disconnect: (provider) => request(`/integrations/${provider}`, { method: "DELETE" }),
  deleteData: () => request("/me/data", { method: "DELETE" }),
  metrics: () => request("/metrics"),
};

/** Follow a run's Server-Sent Events. fetch() is used (not EventSource) so the auth header can be sent. */
export function streamRun(runId, onEvent, signal) {
  (async () => {
    let after = -1;
    while (!signal.aborted) {
      try {
        const token = getToken();
        const res = await fetch(`${API}/runs/${runId}/events?after=${after}`, {
          headers: token ? { Authorization: `Bearer ${token}` } : {}, signal,
        });
        if (!res.ok || !res.body) throw new Error("stream failed");
        const reader = res.body.getReader();
        const dec = new TextDecoder();
        let buf = "";
        for (;;) {
          const { done, value } = await reader.read();
          if (done) return; // server closes after a terminal event
          buf += dec.decode(value, { stream: true });
          let i;
          while ((i = buf.indexOf("\n\n")) !== -1) {
            const block = buf.slice(0, i);
            buf = buf.slice(i + 2);
            let type = "message", data = "";
            for (const line of block.split("\n")) {
              if (line.startsWith("event:")) type = line.slice(6).trim();
              else if (line.startsWith("data:")) data += line.slice(5).trim();
            }
            if (!data) continue;
            const payload = JSON.parse(data);
            after = Math.max(after, payload.seq ?? after);
            onEvent({ type, data: payload });
          }
        }
      } catch (e) {
        if (signal.aborted) return;
        await new Promise((r) => setTimeout(r, 1500)); // reconnect and resume after the last seq
      }
    }
  })();
}
