// Brimlo Support — chat UI logic. No framework, no build step.

const MAX_ATTACHMENTS = 6;
const BOTTOM_THRESHOLD_PX = 80;

const chatScroll = document.getElementById("chat-scroll");
const messagesEl = document.getElementById("messages");
const jumpLatestBtn = document.getElementById("jump-latest");
const dropzoneOverlay = document.getElementById("dropzone-overlay");
const appEl = document.querySelector(".app");

const form = document.getElementById("composer-form");
const messageInput = document.getElementById("message-input");
const sendBtn = document.getElementById("send-btn");
const attachBtn = document.getElementById("attach-btn");
const fileInput = document.getElementById("file-input");
const attachmentsStrip = document.getElementById("attachments-strip");
const attachmentsNote = document.getElementById("attachments-note");

const lightbox = document.getElementById("lightbox");
const lightboxImg = document.getElementById("lightbox-img");
const lightboxClose = document.getElementById("lightbox-close");

const liveRegion = document.getElementById("live-region");

/** @type {File[]} */
let pendingFiles = [];
let isAtBottom = true;
let typingEl = null;

// ---------------------------------------------------------------
// Intro / empty state
// ---------------------------------------------------------------

function renderIntro() {
  const intro = document.createElement("li");
  intro.className = "intro";
  intro.innerHTML = `
    <h1>How can we help?</h1>
    <p>Ask about an order, or start a return.</p>
  `;
  messagesEl.appendChild(intro);
}
renderIntro();

// ---------------------------------------------------------------
// Scroll handling — never yank the user back down if they scrolled up
// ---------------------------------------------------------------

function checkAtBottom() {
  const distance = chatScroll.scrollHeight - chatScroll.scrollTop - chatScroll.clientHeight;
  isAtBottom = distance < BOTTOM_THRESHOLD_PX;
  if (isAtBottom) jumpLatestBtn.hidden = true;
}

chatScroll.addEventListener("scroll", checkAtBottom, { passive: true });

function scrollToBottom(behavior = "smooth") {
  chatScroll.scrollTo({ top: chatScroll.scrollHeight, behavior });
  isAtBottom = true;
  jumpLatestBtn.hidden = true;
}

jumpLatestBtn.addEventListener("click", () => scrollToBottom("smooth"));

function onMessageAppended() {
  const intro = messagesEl.querySelector(".intro");
  if (intro) intro.remove();

  if (isAtBottom) {
    scrollToBottom(chatScroll.dataset.hasScrolled ? "smooth" : "auto");
    chatScroll.dataset.hasScrolled = "1";
  } else {
    jumpLatestBtn.hidden = false;
  }
}

// ---------------------------------------------------------------
// Rendering messages
// ---------------------------------------------------------------

function createImageGrid(urls) {
  if (!urls.length) return null;
  const grid = document.createElement("div");
  grid.className = "bubble-images";
  for (const url of urls) {
    const img = document.createElement("img");
    img.src = url;
    img.alt = "Attached photo";
    img.addEventListener("click", () => openLightbox(url));
    grid.appendChild(img);
  }
  return grid;
}

function appendUserMessage(text, imageUrls) {
  const li = document.createElement("li");
  li.className = "msg msg-user";

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  const grid = createImageGrid(imageUrls);
  if (grid) bubble.appendChild(grid);

  if (text) {
    const textEl = document.createElement("div");
    textEl.className = "bubble-text";
    textEl.textContent = text;
    bubble.appendChild(textEl);
  }

  li.appendChild(bubble);
  messagesEl.appendChild(li);
  onMessageAppended();
}

function appendAssistantMessage(text, { isError = false } = {}) {
  const li = document.createElement("li");
  li.className = "msg msg-assistant msg-enter";

  const bubble = document.createElement("div");
  bubble.className = "bubble" + (isError ? " bubble-error" : "");

  const textEl = document.createElement("div");
  textEl.className = "bubble-text";
  textEl.textContent = text;
  bubble.appendChild(textEl);

  li.appendChild(bubble);
  messagesEl.appendChild(li);
  onMessageAppended();

  liveRegion.textContent = text;
}

function showTyping() {
  typingEl = document.createElement("li");
  typingEl.className = "msg msg-assistant msg-typing";
  typingEl.innerHTML = `
    <div class="bubble bubble-typing">
      <span class="sr-only">Assistant is typing</span>
      <span class="dot" aria-hidden="true"></span>
      <span class="dot" aria-hidden="true"></span>
      <span class="dot" aria-hidden="true"></span>
    </div>
  `;
  messagesEl.appendChild(typingEl);
  onMessageAppended();
}

function hideTyping() {
  typingEl?.remove();
  typingEl = null;
}

// ---------------------------------------------------------------
// Lightbox
// ---------------------------------------------------------------

function openLightbox(url) {
  lightboxImg.src = url;
  lightbox.hidden = false;
  lightboxClose.focus();
}

function closeLightbox() {
  lightbox.hidden = true;
  lightboxImg.src = "";
}

lightboxClose.addEventListener("click", closeLightbox);
lightbox.addEventListener("click", (event) => {
  if (event.target === lightbox) closeLightbox();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !lightbox.hidden) closeLightbox();
});

// ---------------------------------------------------------------
// Attachments — file picker + drag & drop
// ---------------------------------------------------------------

function addFiles(fileList) {
  const incoming = Array.from(fileList).filter((f) => f.type.startsWith("image/"));
  const room = MAX_ATTACHMENTS - pendingFiles.length;

  if (incoming.length > room) {
    attachmentsNote.hidden = false;
    clearTimeout(addFiles._noteTimer);
    addFiles._noteTimer = setTimeout(() => (attachmentsNote.hidden = true), 2800);
  }

  pendingFiles = pendingFiles.concat(incoming.slice(0, Math.max(room, 0)));
  renderAttachmentsStrip();
  updateSendState();
}

function removeFile(index) {
  pendingFiles.splice(index, 1);
  renderAttachmentsStrip();
  updateSendState();
}

function renderAttachmentsStrip() {
  attachmentsStrip.innerHTML = "";
  attachmentsStrip.hidden = pendingFiles.length === 0;

  pendingFiles.forEach((file, index) => {
    const thumb = document.createElement("div");
    thumb.className = "attachment-thumb";

    const img = document.createElement("img");
    img.src = URL.createObjectURL(file);
    img.alt = file.name;
    thumb.appendChild(img);

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "attachment-remove";
    removeBtn.setAttribute("aria-label", `Remove ${file.name}`);
    removeBtn.textContent = "×";
    removeBtn.addEventListener("click", () => removeFile(index));
    thumb.appendChild(removeBtn);

    attachmentsStrip.appendChild(thumb);
  });
}

attachBtn.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  addFiles(fileInput.files);
  fileInput.value = "";
});

let dragDepth = 0;
appEl.addEventListener("dragenter", (event) => {
  if (!event.dataTransfer?.types.includes("Files")) return;
  dragDepth += 1;
  dropzoneOverlay.hidden = false;
});
appEl.addEventListener("dragover", (event) => event.preventDefault());
appEl.addEventListener("dragleave", () => {
  dragDepth = Math.max(0, dragDepth - 1);
  if (dragDepth === 0) dropzoneOverlay.hidden = true;
});
appEl.addEventListener("drop", (event) => {
  event.preventDefault();
  dragDepth = 0;
  dropzoneOverlay.hidden = true;
  if (event.dataTransfer?.files?.length) addFiles(event.dataTransfer.files);
});

// ---------------------------------------------------------------
// Composer — auto-resizing textarea, enter-to-send
// ---------------------------------------------------------------

function autoResize() {
  messageInput.style.height = "auto";
  messageInput.style.height = `${Math.min(messageInput.scrollHeight, 140)}px`;
}

function updateSendState() {
  const hasContent = messageInput.value.trim().length > 0 || pendingFiles.length > 0;
  sendBtn.disabled = !hasContent;
}

messageInput.addEventListener("input", () => {
  autoResize();
  updateSendState();
});

messageInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    form.requestSubmit();
  }
});

// ---------------------------------------------------------------
// Send
// ---------------------------------------------------------------

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = messageInput.value.trim();
  const files = pendingFiles;
  if (!text && files.length === 0) return;

  const imageUrls = files.map((f) => URL.createObjectURL(f));
  appendUserMessage(text, imageUrls);

  messageInput.value = "";
  pendingFiles = [];
  renderAttachmentsStrip();
  autoResize();
  updateSendState();
  messageInput.focus();

  showTyping();

  try {
    const formData = new FormData();
    formData.append("message", text);
    for (const file of files) formData.append("images", file, file.name);

    const response = await fetch("/api/chat", {
      method: "POST",
      body: formData,
      credentials: "same-origin",
    });
    const data = await response.json();

    hideTyping();

    if (!response.ok) {
      appendAssistantMessage(data.error || "Something went wrong. Please try again.", {
        isError: true,
      });
      return;
    }

    appendAssistantMessage(data.reply);
  } catch (err) {
    hideTyping();
    appendAssistantMessage("Couldn't reach the server. Please try again.", { isError: true });
  }
});

updateSendState();
