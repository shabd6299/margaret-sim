# Margaret: a voice practice conversation for care students

A Python web prototype in which a care student talks with **Margaret**, a fictional 82-year-old care-home resident with mild memory loss who is reluctant to shower. The goal is not to win the shower, but to practise communication, consent and dignity.

## Features

- Voice or typed input, with spoken replies (Edge TTS)
- Tone detection (patient, rushed, mixed, neutral) that changes how Margaret responds
- Conversation history and simple observations, such as whether the student asked permission
- Pauses the session and points to a trainer if the student appears distressed
- End-of-session feedback on communication, consent and dignity
- Local Llama 3 through Ollama by default, or a hosted model with your own API key
- Scripted fallback replies and feedback if the model is unavailable

## Tech stack

FastAPI, httpx, Edge TTS, Ollama, the browser Web Speech API, and plain HTML/CSS/JavaScript.

## How it works

1. The browser captures speech (or typed text) and sends it to the FastAPI server.
2. Regex rules check for distress first, then classify the student's tone.
3. The tone and session observations are added to Margaret's system prompt.
4. The LLM writes a short reply, which Edge TTS turns into audio.
5. At the end, the LLM reviews the transcript and returns feedback.

## Project structure

```
app/
  main.py      API routes
  engine.py    tone, distress, prompts, feedback
  llm.py       LLM providers
  tts.py       text to speech
static/        web interface
requirements.txt
```

## Getting started

You need Python 3.11+, [Ollama](https://ollama.com) (or an API key), internet access for Edge TTS, and a browser with speech recognition such as Chrome for voice input.

```bash
git clone https://github.com/shabd6299/margaret-sim.git
cd margaret-sim
python3 -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
ollama pull llama3
uvicorn app.main:app --reload --port 8000
```

Open http://127.0.0.1:8000. If the microphone is blocked, type instead.

To use a hosted model, choose a provider under **LLM settings**, paste your key, enter a current model name and save. The built-in default model names may be out of date.

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health check |
| POST | `/api/session/start` | Start a session |
| POST | `/api/session/{id}/turn` | Send what the student said |
| POST | `/api/session/{id}/end` | End and get feedback |
## Cost per session
With local Llama 3 and Edge TTS there is no paid API call, so the running cost is effectively electricity only. A hosted speech-and-LLM version would add speech-to-text, model and text-to-speech charges.
## Limitations

- Prototype for local use only. There is no authentication, and a custom base URL is requested by the server, so do not deploy it publicly as is.
- The API key is saved in the browser's localStorage.
- Sessions are held in memory and are lost when the server restarts.
- Tone and distress detection use keyword rules and can be wrong. This is not a safety or clinical tool.

## Privacy

All people in this prototype are fictional. Do not enter real student or resident data. Speech recognition and Edge TTS may use online services, and hosted LLMs receive the conversation.
