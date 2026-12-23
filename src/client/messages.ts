import { renderMarkdown } from "./markdown";
import { toast } from "./toast";
import { errorMessage } from "./utils";

type Message = {
  id: string;
  created_at: string;
  sender_id: string;
  receiver_id: string;
  message: string;
  is_visible: boolean;
};

const conversation = document.querySelector<HTMLElement>("#conversation");
const space = document.querySelector<HTMLElement>(".message-space");
const status = document.querySelector<HTMLElement>("#message-status");
const form = document.querySelector<HTMLFormElement>("#message-form");
const input = document.querySelector<HTMLInputElement>("#message");
const senderId = conversation?.dataset.senderId ?? "";
const receiverId = conversation?.dataset.receiverId ?? "";
const failure = "The message could not be sent. Please try again.";

let reconnectDelay = 1000;
let pingTimer: number | undefined;
let pollTimer: number | undefined;

function isMessage(value: unknown): value is Message {
  if (typeof value !== "object" || value === null) return false;
  const message = value as Record<string, unknown>;
  return (
    ["id", "created_at", "sender_id", "receiver_id", "message"].every((key) => typeof message[key] === "string") &&
    typeof message.is_visible === "boolean"
  );
}

function createMessage(message: Message): HTMLElement {
  const sent = message.sender_id === senderId;
  const card = document.createElement("article");
  card.className = `message card ${sent ? "you" : ""}`;
  card.id = message.id;
  card.dataset.createdAt = message.created_at;
  const body = document.createElement("div");
  body.className = "card-body p-3";
  const content = document.createElement("div");
  content.className = "card-text";
  content.innerHTML = renderMarkdown(message.message);
  body.appendChild(content);

  if (sent) {
    // `base.ts` asks for confirmation before it submits.
    const deletion = document.createElement("form");
    deletion.method = "post";
    deletion.action = `/community/messages/${encodeURIComponent(message.receiver_id)}/${encodeURIComponent(message.id)}`;
    deletion.className = "text-end mt-2";
    deletion.dataset.confirm = "It disappears for both of you. You can restore it from Deleted Messages.";
    deletion.dataset.confirmTitle = "Delete Message?";
    deletion.dataset.confirmAction = "Delete";
    const button = document.createElement("button");
    button.type = "submit";
    button.className = "btn btn-danger btn-sm";
    button.textContent = "Delete";
    deletion.appendChild(button);
    body.appendChild(deletion);
  }
  card.appendChild(body);
  return card;
}

/** Adds, keeps, or removes messages so the conversation stays complete and in order. */
function showMessages(messages: Message[]) {
  if (!space) return;
  const atBottom = space.scrollHeight - space.scrollTop - space.clientHeight < 80;
  let added = false;
  for (const message of messages) {
    const existing = document.getElementById(message.id);
    if (!message.is_visible) existing?.remove();
    if (!message.is_visible || existing) continue;
    const later = [...space.children].find(
      (element) => element instanceof HTMLElement && (element.dataset.createdAt ?? "") > message.created_at,
    );
    space.insertBefore(createMessage(message), later ?? null);
    added = true;
  }
  if (added && atBottom) space.scrollTop = space.scrollHeight;
  showStatus(space.childElementCount ? "" : "No messages yet. Say hello.");
}

function showStatus(text: string, retry = false) {
  if (!status) return;
  status.hidden = !text;
  status.textContent = text;
  if (!retry) return;
  const button = document.createElement("button");
  button.type = "button";
  button.className = "btn btn-secondary btn-sm ms-2";
  button.textContent = "Try Again";
  button.addEventListener("click", () => void loadMessages());
  status.appendChild(button);
}

async function loadMessages() {
  try {
    const params = new URLSearchParams({ sender_id: senderId, receiver_id: receiverId });
    const response = await fetch(`/api/messages?${params}`);
    if (response.status === 401) {
      location.assign("/login");
      return;
    }
    if (!response.ok) throw new Error(`Could not load messages: ${response.status}`);
    const messages: unknown = await response.json();
    if (!Array.isArray(messages)) throw new Error("Invalid message response.");
    showMessages(messages.filter(isMessage).reverse());
  } catch (error) {
    console.error(error);
    // A failed refresh keeps the messages that are already on the page.
    if (!space?.childElementCount) showStatus("Messages could not be loaded.", true);
  }
}

function handlePayload(data: string) {
  let payload: unknown;
  try {
    payload = JSON.parse(data);
  } catch {
    return;
  }
  if (typeof payload !== "object" || payload === null || !("type" in payload)) return;
  if (payload.type === "message" && "data" in payload && isMessage(payload.data)) showMessages([payload.data]);
  else if (payload.type === "message_deleted" || payload.type === "message_restored") void loadMessages();
}

function connectSocket() {
  const protocol = location.protocol === "https:" ? "wss" : "ws";
  const socket = new WebSocket(`${protocol}://${location.host}/ws/dm/${encodeURIComponent(receiverId)}`);
  socket.addEventListener("open", () => {
    reconnectDelay = 1000;
    window.clearInterval(pollTimer);
    pollTimer = undefined;
    // Picks up what arrived before the socket was open.
    void loadMessages();
    pingTimer = window.setInterval(() => {
      if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify({ type: "ping" }));
    }, 30000);
  });
  socket.addEventListener("message", (event) => {
    if (typeof event.data === "string") handlePayload(event.data);
  });
  // A failed connection also ends here, so messages keep arriving while the socket is down.
  socket.addEventListener("close", () => {
    window.clearInterval(pingTimer);
    pollTimer ??= window.setInterval(loadMessages, 5000);
    window.setTimeout(connectSocket, reconnectDelay);
    reconnectDelay = Math.min(reconnectDelay * 2, 30000);
  });
}

async function sendMessage(content: string): Promise<Message> {
  const response = await fetch("/api/messages", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ receiver_id: receiverId, content }),
  });
  if (!response.ok) throw new Error(await errorMessage(response, failure));
  const message: unknown = await response.json();
  if (!isMessage(message)) throw new Error(failure);
  return message;
}

form?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = form.querySelector("button");
  const content = input?.value ?? "";
  if (!input || !button || button.disabled || !content.trim()) return;
  input.value = "";
  button.disabled = true;
  try {
    showMessages([await sendMessage(content)]);
    if (space) space.scrollTop = space.scrollHeight;
  } catch (error) {
    if (!input.value) input.value = content;
    toast(error instanceof TypeError || !(error instanceof Error) ? failure : error.message, "danger");
  } finally {
    button.disabled = false;
    input.focus();
  }
});

if (conversation && receiverId) {
  void loadMessages();
  connectSocket();
}
