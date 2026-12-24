const startBtn = document.getElementById("startBtn");
const talkBtn = document.getElementById("talkBtn");
const endBtn = document.getElementById("endBtn");
const sendBtn = document.getElementById("sendBtn");
const typed = document.getElementById("typed");
const typeForm = document.getElementById("typeForm");
const transcript = document.getElementById("transcript");
const statusEl = document.getElementById("status");
const feedbackEl = document.getElementById("feedback");
const distressEl = document.getElementById("distress");
const distressRestartBtn = document.getElementById("distressRestartBtn");
const liveCaption = document.getElementById("liveCaption");
const stageEl = document.getElementById("stage");
const llmProvider = document.getElementById("llmProvider");
const llmToken = document.getElementById("llmToken");
const llmModel = document.getElementById("llmModel");
const llmBaseUrl = document.getElementById("llmBaseUrl");
const saveLlmBtn = document.getElementById("saveLlmBtn");
const llmStatus = document.getElementById("llmStatus");

const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const LLM_STORAGE_KEY = "margaret-llm-settings";

let sessionId = null;
let busy = false;
let ending = false;
let recognition = null;
let listening = false;
let discardSpeech = false;
let recognitionFailed = false;
let finalTranscript = "";
let interimTranscript = "";

function statusStateFor(text) {
  const value = text.toLowerCase();
  if (value.includes("your turn")) return "turn";
  if (value.includes("listening") || value.includes("done speaking") || value.includes("finishing your sentence")) return "listening";
  if (value.includes("speaking")) return "speaking";
  if (value.includes("thinking") || value.includes("starting") || value.includes("preparing feedback")) return "thinking";
  if (value.includes("trainer") || value.includes("paused")) return "paused";
  if (value.includes("ended")) return "ended";
  if (value.includes("could not") || value.includes("blocked") || value.includes("did not") || value.includes("no speech")) return "error";
  return "ready";
}

function setStatus(text, state) {
  const nextState = state || statusStateFor(text);
  statusEl.textContent = text;
  statusEl.dataset.state = nextState;
  const yourTurn = nextState === "turn";
  stageEl.classList.toggle("turn-ready", yourTurn);
  talkBtn.classList.toggle("ready", yourTurn && !talkBtn.disabled);
}

function currentLlmSettings() {
  return {
    provider: llmProvider.value || "auto",
    api_key: llmToken.value.trim() || null,
    model: llmModel.value.trim() || null,
    base_url: llmBaseUrl.value.trim() || null,
  };
}

function describeLlmSettings(settings) {
  if (!settings.api_key || settings.provider === "ollama") {
    return "Using local Llama 3";
  }
  const provider = settings.provider === "auto" ? "auto-detected provider" : settings.provider;
  const model = settings.model ? ` · ${settings.model}` : "";
  return `Using ${provider}${model}`;
}

function loadLlmSettings() {
  try {
    const saved = JSON.parse(localStorage.getItem(LLM_STORAGE_KEY) || "null");
    if (!saved) return;
    llmProvider.value = saved.provider || "auto";
    llmToken.value = saved.api_key || "";
    llmModel.value = saved.model || "";
    llmBaseUrl.value = saved.base_url || "";
  } catch (error) {
    console.error(error);
  }
  llmStatus.textContent = describeLlmSettings(currentLlmSettings());
}

function saveLlmSettings() {
  const settings = currentLlmSettings();
  if (settings.provider === "custom" && settings.api_key && !settings.base_url) {
    llmStatus.textContent = "Add a base URL for a custom LLM.";
    return;
  }
  localStorage.setItem(LLM_STORAGE_KEY, JSON.stringify(settings));
  llmStatus.textContent = `${describeLlmSettings(settings)}. Saved for this browser.`;
}

function setBusy(nextBusy) {
  busy = nextBusy;
  const active = Boolean(sessionId) && !busy;
  talkBtn.disabled = !active || !SpeechRecognition;
  endBtn.disabled = !sessionId || ending;
  typed.disabled = !active;
  sendBtn.disabled = !active;
  talkBtn.classList.toggle("ready", statusEl.dataset.state === "turn" && !talkBtn.disabled);
}

function clearTranscript() {
  transcript.innerHTML = "";
}

function addBubble(role, text) {
  const empty = transcript.querySelector(".empty");
  if (empty) empty.remove();
  const bubble = document.createElement("div");
  bubble.className = `bubble ${role}`;
  const who = document.createElement("span");
  who.className = "who";
  who.textContent = role === "student" ? "You" : role === "trainer" ? "Trainer" : "Margaret";
  const body = document.createElement("span");
  body.textContent = text;
  bubble.append(who, body);
  transcript.append(bubble);
  transcript.scrollTop = transcript.scrollHeight;
}

function playAudio(base64) {
  if (!base64) return Promise.resolve();
  return new Promise((resolve) => {
    const audio = new Audio(`data:audio/mpeg;base64,${base64}`);
    audio.onended = resolve;
    audio.onerror = resolve;
    audio.play().catch(resolve);
  });
}

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...(body || {}), llm: currentLlmSettings() }),
  });
  if (!response.ok) {
    const detail = await response.text();
    throw new Error(detail || "Request failed");
  }
  return response.json();
}

function showFeedback(feedback) {
  document.getElementById("fbCommunication").textContent = feedback.communication;
  document.getElementById("fbConsent").textContent = feedback.consent;
  document.getElementById("fbDignity").textContent = feedback.dignity;
  feedbackEl.classList.remove("hidden");
  feedbackEl.scrollIntoView({ behavior: "smooth", block: "start" });
}

async function startSession() {
  stopListening(false);
  ending = false;
  setBusy(true);
  setStatus("Starting the conversation...", "starting");
  feedbackEl.classList.add("hidden");
  distressEl.classList.add("hidden");
  clearTranscript();
  try {
    const data = await postJson("/api/session/start");
    sessionId = data.session.id;
    addBubble("margaret", data.reply);
    setStatus("Margaret is speaking", "speaking");
    await playAudio(data.audio_base64);
    setStatus("Your turn. Speak or type.", "turn");
    startBtn.textContent = "Restart conversation";
  } catch (error) {
    setStatus("Could not start the session.", "error");
    console.error(error);
  } finally {
    setBusy(false);
  }
}

async function sendTurn(text) {
  const spoken = text.trim();
  if (!spoken || !sessionId || busy) return;
  setBusy(true);
  addBubble("student", spoken);
  typed.value = "";
  setStatus("Margaret is thinking...", "thinking");
  try {
    const data = await postJson(`/api/session/${sessionId}/turn`, { text: spoken });
    addBubble(data.speaker === "trainer" ? "trainer" : "margaret", data.reply);
    setStatus(data.speaker === "trainer" ? "Practice paused" : "Margaret is speaking", data.speaker === "trainer" ? "paused" : "speaking");
    await playAudio(data.audio_base64);
    if (data.paused_for_distress) {
      distressEl.classList.remove("hidden");
      sessionId = null;
      setStatus("Please speak with your trainer.", "paused");
      setBusy(true);
      talkBtn.disabled = true;
      endBtn.disabled = true;
      typed.disabled = true;
      sendBtn.disabled = true;
      return;
    }
    setStatus("Your turn. Speak or type.", "turn");
  } catch (error) {
    setStatus("That turn did not go through. Try again.", "error");
    console.error(error);
  } finally {
    if (sessionId) setBusy(false);
  }
}

async function endSession() {
  if (!sessionId) {
    setStatus("Start a conversation first.", "ready");
    return;
  }
  if (ending) return;
  stopListening(false);
  ending = true;
  setBusy(true);
  setStatus("Preparing feedback...", "feedback");
  try {
    const data = await postJson(`/api/session/${sessionId}/end`);
    showFeedback(data.feedback);
    sessionId = null;
    setStatus("Session ended. Read the feedback below.", "ended");
    startBtn.textContent = "Start another conversation";
  } catch (error) {
    ending = false;
    setStatus("Could not prepare feedback.", "error");
    console.error(error);
    setBusy(false);
  }
}

function resetTalkButton() {
  talkBtn.classList.remove("live");
  talkBtn.textContent = SpeechRecognition ? "Talk" : "Voice not supported";
}

function spokenText() {
  return `${finalTranscript} ${interimTranscript}`.replace(/\s+/g, " ").trim();
}

function showLiveCaption() {
  const text = spokenText();
  liveCaption.textContent = text || "Listening... finish your sentence, then click Done speaking.";
  liveCaption.classList.remove("hidden");
}

function hideLiveCaption() {
  liveCaption.textContent = "";
  liveCaption.classList.add("hidden");
}

function clearSpeechBuffer() {
  finalTranscript = "";
  interimTranscript = "";
}

function setupRecognition() {
  if (!SpeechRecognition) {
    talkBtn.textContent = "Voice not supported";
    setStatus("This browser has no speech recognition. You can type instead.", "error");
    return;
  }
  recognition = new SpeechRecognition();
  recognition.lang = "en-GB";
  recognition.interimResults = true;
  recognition.continuous = true;
  recognition.onresult = (event) => {
    interimTranscript = "";
    for (let i = event.resultIndex; i < event.results.length; i += 1) {
      const piece = event.results[i][0].transcript;
      if (event.results[i].isFinal) {
        finalTranscript = `${finalTranscript} ${piece}`.trim();
      } else {
        interimTranscript = `${interimTranscript} ${piece}`.trim();
      }
    }
    showLiveCaption();
  };
  recognition.onerror = (event) => {
    if (event.error === "aborted") return;
    if (listening && (event.error === "no-speech" || event.error === "network")) {
      return;
    }
    listening = false;
    recognitionFailed = true;
    hideLiveCaption();
    clearSpeechBuffer();
    resetTalkButton();
    if (event.error === "not-allowed" || event.error === "service-not-allowed") {
      setStatus("Microphone access is blocked. Allow the mic, or type instead.", "error");
    } else {
      setStatus("I could not hear that. Click Talk to try again, or type.", "error");
    }
    if (sessionId) setBusy(false);
  };
  recognition.onend = () => {
    if (listening) {
      try {
        recognition.start();
      } catch (error) {
        setStatus("Still listening... click Done speaking when you finish.", "listening");
      }
      return;
    }
    if (recognitionFailed) {
      recognitionFailed = false;
      discardSpeech = false;
      hideLiveCaption();
      clearSpeechBuffer();
      resetTalkButton();
      return;
    }
    const spoken = discardSpeech ? "" : spokenText();
    const shouldReportEmpty = !discardSpeech;
    discardSpeech = false;
    hideLiveCaption();
    clearSpeechBuffer();
    resetTalkButton();
    if (spoken) {
      sendTurn(spoken);
    } else if (shouldReportEmpty && sessionId && !busy) {
      setStatus("No speech captured. Click Talk, speak, then click Done speaking.", "error");
    }
  };
}

function startListening() {
  if (!recognition || busy || !sessionId || listening) return;
  clearSpeechBuffer();
  recognitionFailed = false;
  listening = true;
  talkBtn.classList.add("live");
  talkBtn.textContent = "Done speaking";
  setStatus("Listening... click Done speaking when you finish.", "listening");
  showLiveCaption();
  try {
    recognition.start();
  } catch (error) {
    listening = false;
    hideLiveCaption();
    resetTalkButton();
    setStatus("Could not start listening. Click Talk to try again.", "error");
  }
}

function stopListening(submit = true) {
  if (!recognition || !listening) return;
  listening = false;
  discardSpeech = !submit;
  if (!submit) {
    hideLiveCaption();
    resetTalkButton();
  } else {
    setStatus("Finishing your sentence...", "listening");
  }
  try {
    recognition.stop();
  } catch (error) {
    resetTalkButton();
  }
}

function toggleListening() {
  if (listening) {
    stopListening(true);
    return;
  }
  startListening();
}

startBtn.addEventListener("click", startSession);
distressRestartBtn.addEventListener("click", startSession);
endBtn.addEventListener("click", endSession);
saveLlmBtn.addEventListener("click", saveLlmSettings);
loadLlmSettings();
typeForm.addEventListener("submit", (event) => {
  event.preventDefault();
  sendTurn(typed.value);
});

talkBtn.addEventListener("click", toggleListening);

setupRecognition();
