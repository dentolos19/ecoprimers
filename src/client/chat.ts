import { renderMarkdown } from "./markdown";
import { toast } from "./toast";
import { errorMessage } from "./utils";

type Message = { role: "bot" | "user"; content: string };

const messagesElement = document.querySelector<HTMLElement>("#messages");
const formElement = document.querySelector<HTMLFormElement>("#form");
const inputElement = document.querySelector<HTMLInputElement>("#content");
const buttonElement = document.querySelector<HTMLButtonElement>("#form button");

const failure = "Eco Bot is unavailable. Please try again.";
const messages: Message[] = [{ role: "bot", content: "Hello! How can I help you today?" }];

function renderMessages(thinking = false) {
  if (!messagesElement) return;
  const cards = messages.map(({ role, content }) => {
    const card = document.createElement("div");
    card.className = "container card";
    const cardBody = document.createElement("div");
    cardBody.className = "card-body";
    const cardTitle = document.createElement("h2");
    cardTitle.className = "card-title h5";
    cardTitle.textContent = role === "bot" ? "Eco Bot" : "You";
    const cardText = document.createElement("div");
    cardText.className = "card-text text-break";
    cardText.innerHTML = renderMarkdown(content);
    cardBody.append(cardTitle, cardText);
    card.appendChild(cardBody);
    return card;
  });
  messagesElement.replaceChildren(...cards);

  if (thinking) {
    const status = document.createElement("p");
    status.className = "container text-body-secondary";
    status.textContent = "Eco Bot is typing…";
    messagesElement.appendChild(status);
  }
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

renderMessages();
