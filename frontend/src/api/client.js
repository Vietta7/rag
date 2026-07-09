const BASE = "/api";

async function json(res) {
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status}: ${text || res.statusText}`);
  }
  return res.json();
}

export const api = {
  // Models
  listModels: () => fetch(`${BASE}/models`).then(json),

  // Conversations
  listConversations: () => fetch(`${BASE}/conversations`).then(json),
  getConversation: (id) => fetch(`${BASE}/conversations/${id}`).then(json),
  deleteConversation: (id) =>
    fetch(`${BASE}/conversations/${id}`, { method: "DELETE" }).then(json),
  renameConversation: (id, title) =>
    fetch(`${BASE}/conversations/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ title }),
    }).then(json),

  // Documents
  listDocuments: () => fetch(`${BASE}/documents`).then(json),
  uploadDocument: (file) => {
    const fd = new FormData();
    fd.append("file", file);
    return fetch(`${BASE}/documents/upload`, { method: "POST", body: fd }).then(json);
  },
  ingestUrl: (url) =>
    fetch(`${BASE}/documents/url`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    }).then(json),
  deleteDocument: (id) =>
    fetch(`${BASE}/documents/${id}`, { method: "DELETE" }).then(json),
};

/**
 * Stream a chat completion via SSE (manual fetch parsing).
 * Callbacks: onMeta, onToken, onError, onDone
 */
export async function streamChat(
  { conversationId, message, model, useRag, useWeb },
  { onMeta, onToken, onError, onDone, onToolCall, onToolResult, onWebSources, signal }
) {
  const res = await fetch(`${BASE}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      conversation_id: conversationId,
      message,
      model,
      use_rag: useRag,
      use_web: useWeb,
    }),
    signal,
  });

  if (!res.ok || !res.body) {
    const text = await res.text().catch(() => "");
    onError?.(new Error(text || `HTTP ${res.status}`));
    return;
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    const events = buffer.split("\n\n");
    buffer = events.pop() || "";

    for (const evt of events) {
      const lines = evt.split("\n");
      let event = "message";
      let data = "";
      for (const line of lines) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) data += line.slice(5).trim();
      }
      if (!data) continue;
      let parsed;
      try {
        parsed = JSON.parse(data);
      } catch {
        continue;
      }
      if (event === "meta") onMeta?.(parsed);
      else if (event === "token") onToken?.(parsed.content);
      else if (event === "tool_call") onToolCall?.(parsed);
      else if (event === "tool_result") onToolResult?.(parsed);
      else if (event === "web_sources") onWebSources?.(parsed.sources);
      else if (event === "error") onError?.(new Error(parsed.message));
      else if (event === "done") onDone?.(parsed);
    }
  }
}
