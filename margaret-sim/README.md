# Margaret practice conversation

A simple Python web prototype for care students. The student speaks with Margaret, a fictional 82-year-old resident with mild memory loss who is reluctant to shower.

## What it does

- Takes voice input and replies by voice
- Keeps Margaret in character and remembers the conversation
- Responds differently to rushed or forceful speech than to patient, respectful speech
- Pauses and directs the student to a trainer if the student sounds genuinely distressed
- Ends with short feedback on communication, consent, and dignity

All people in this prototype are fictional. Do not enter real student or resident data.

## Requirements

- Python 3.11+
- [Ollama](https://ollama.com) running locally with `llama3`, or an API token for another LLM
- A Chromium browser for microphone speech recognition
- Internet access for Edge TTS voices and hosted LLM APIs

## Run

```bash
cd /Users/aakash/aakash/margaret-sim
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
ollama pull llama3
uvicorn app.main:app --reload --port 8000
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

If the microphone is blocked, use the type box. The conversation logic is the same.

To use a hosted model, paste the provider token in **LLM settings** and save. Leave the token empty to keep using local Llama 3. Custom OpenAI-compatible APIs also need a base URL.

## Cost per session

This prototype uses local Llama 3 and Edge TTS. There is no paid API call, so the running cost per session is effectively electricity only. A hosted speech-and-LLM version would add speech-to-text, model, and text-to-speech charges.
