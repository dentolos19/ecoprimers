import { renderMarkdown } from "./markdown";
import { toast } from "./toast";
import { errorMessage } from "./utils";

type Message = { role: "bot" | "user"; content: string };

const messagesElement = document.querySelector<HTMLElement>("#messages");
const formElement = document.querySelector<HTMLFormElement>("#form");
const inputElement = document.querySelector<HTMLInputElement>("#content");
const buttonElement = document.querySelector<HTMLButtonElement>("#form button");
const suggestionsElement = document.querySelector<HTMLElement>("#suggestions");

const failure = "Eco Bot is unavailable. Please try again.";
const messages: Message[] = [{ role: "bot", content: "Hello! What would you like to do greener?" }];

function createBubble({ role, content }: Message) {
  const message = document.createElement("article");
  message.className = `message ${role === "user" ? "you" : ""}`;
  message.ariaLabel = role === "bot" ? "Eco Bot" : "You";
  const bubble = document.createElement("div");
  bubble.className = "bubble markdown";
  bubble.innerHTML = renderMarkdown(content);
  message.appendChild(bubble);
  return message;
}

function renderMessages(thinking = false) {
  if (!messagesElement) return;
  messagesElement.replaceChildren(...messages.map(createBubble));

  if (thinking) {
    const status = document.createElement("p");
    status.className = "text-body-secondary m-0";
    status.textContent = "Eco Bot is typing…";
    messagesElement.appendChild(status);
  }
  if (suggestionsElement) suggestionsElement.hidden = messages.length > 1;
  messagesElement.scrollTop = messagesElement.scrollHeight;
}

async function ask(prompt: string, history: Message[]): Promise<string> {
  const response = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ prompt, history }),
  });
  if (!response.ok) throw new Error(await errorMessage(response, failure));
  const data: unknown = await response.json();
  if (typeof data !== "object" || data === null || !("response" in data) || typeof data.response !== "string")
    throw new Error(failure);
  return data.response;
}

formElement?.addEventListener("submit", async (event) => {
  event.preventDefault();
  const content = inputElement?.value.trim();
  if (!inputElement || !buttonElement || !content || buttonElement.disabled) return;

  // The server uses and pays for only the recent part of the conversation.
  const history = messages.slice(-20);
  messages.push({ role: "user", content });
  inputElement.value = "";
  buttonElement.disabled = true;
  renderMessages(true);

  try {
    messages.push({ role: "bot", content: await ask(content, history) });
  } catch (error) {
    // Puts the question back, so sending it again is one tap.
    messages.pop();
    if (!inputElement.value) inputElement.value = content;
    toast(error instanceof TypeError || !(error instanceof Error) ? failure : error.message, "danger");
  } finally {
    buttonElement.disabled = false;
    renderMessages();
    inputElement.focus();
  }
});

suggestionsElement?.addEventListener("click", (event) => {
  if (!(event.target instanceof HTMLButtonElement) || !inputElement || !formElement) return;
  inputElement.value = event.target.textContent?.replace(/\s+/g, " ").trim() ?? "";
  formElement.requestSubmit();
});

renderMessages();
