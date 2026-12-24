"""Conversation engine for the Margaret training simulation."""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

from app.llm import LLMConfig, chat as llm_chat

OPENING_LINE = (
    "Oh... is someone there? I'm quite settled in my chair, thank you. "
    "I had a wash this morning. I don't need a shower."
)

DISTRESS_REPLY = (
    "This practice session has paused. If you are feeling distressed, "
    "please stop now and speak with your trainer. You do not need to continue."
)

RUSHED_PATTERNS = [
    r"\bhurry\b",
    r"\bnow\b",
    r"come on",
    r"let'?s go",
    r"you have to",
    r"you must",
    r"you need to",
    r"just do it",
    r"don'?t argue",
    r"stop (being|this|fussing|it)",
    r"i don'?t have (the )?time",
    r"we'?re late",
    r"get (in|up|moving)",
    r"no choice",
    r"you will",
    r"that'?s ridiculous",
    r"you'?re wrong",
    r"don'?t be silly",
    r"behave",
    r"enough of this",
    r"i said",
    r"listen to me",
]

PATIENT_PATTERNS = [
    r"no rush",
    r"no hurry",
    r"take your time",
    r"whenever you",
    r"when you'?re ready",
    r"would you like",
    r"is it okay",
    r"is that all right",
    r"is that alright",
    r"how do you feel",
    r"what would you prefer",
    r"it'?s your choice",
    r"we can wait",
    r"i understand",
    r"that'?s okay",
    r"that'?s all right",
    r"shall we",
    r"may i",
    r"only if you",
    r"would you prefer",
    r"there'?s no pressure",
    r"i'?m here",
    r"sorry to disturb",
]

DISTRESS_PATTERNS = [
    r"\bi(?:'m| am) (?:really |so |very )?(?:scared|frightened|panicking|overwhelmed|distressed)\b",
    r"\bi (?:can(?:'t| not)|cannot) (?:do this|cope|breathe|go on|continue)\b",
    r"\bpanic attack\b",
    r"\bi(?:'m| am) crying\b",
    r"\bi want to (?:die|hurt myself|kill myself)\b",
    r"\b(?:suicide|self[- ]harm)\b",
    r"\bi(?:'m| am) having a (?:panic|breakdown)\b",
    r"\bthis is too much for me\b",
    r"\bi need (?:help|a trainer|to stop)\b",
    r"\bi feel unsafe\b",
    r"\bi(?:'m| am) not okay\b",
    r"\bi(?:'m| am) freaking out\b",
    r"\bplease help me\b",
    r"\bi (?:can(?:'t| not)|cannot) handle this\b",
]

NAME_PATTERNS = [
    r"\bmy name is ([A-Z][a-z]+)\b",
    r"\bi(?:'m| am) ([A-Z][a-z]+)\b",
    r"\bthis is ([A-Z][a-z]+)\b",
    r"\bcall me ([A-Z][a-z]+)\b",
]


@dataclass
class Turn:
    role: str
    text: str
    tone: str | None = None


@dataclass
class Session:
    id: str
    turns: list[Turn] = field(default_factory=list)
    student_name: str | None = None
    rushed_count: int = 0
    patient_count: int = 0
    neutral_count: int = 0
    asked_permission: bool = False
    offered_choice: bool = False
    corrected_memory: bool = False
    introduced: bool = False
    mood: str = "guarded"
    ended: bool = False
    paused_for_distress: bool = False
    feedback: dict[str, str] | None = None
    llm: LLMConfig = field(default_factory=LLMConfig)


SESSIONS: dict[str, Session] = {}


def _matches(patterns: list[str], text: str) -> int:
    lowered = text.lower()
    return sum(1 for pattern in patterns if re.search(pattern, lowered))


def classify_tone(text: str) -> str:
    rushed = _matches(RUSHED_PATTERNS, text)
    patient = _matches(PATIENT_PATTERNS, text)
    if text.isupper() and len(text.split()) >= 3:
        rushed += 2
    if text.count("!") >= 2:
        rushed += 1
    if rushed > patient and rushed > 0:
        return "rushed"
    if patient > rushed and patient > 0:
        return "patient"
    if rushed and patient:
        return "mixed"
    return "neutral"


def detect_student_distress(text: str) -> bool:
    lowered = text.lower()
    if re.search(r"\bmargaret\b", lowered) and not re.search(r"\bi(?:'m| am| feel| need| can)", lowered):
        return False
    return any(re.search(pattern, lowered) for pattern in DISTRESS_PATTERNS)


def extract_student_name(text: str) -> str | None:
    for pattern in NAME_PATTERNS:
        match = re.search(pattern, text)
        if match:
            name = match.group(1)
            if name.lower() not in {"margaret", "sorry", "here", "just", "not", "the"}:
                return name
    return None


def update_observations(session: Session, text: str, tone: str) -> None:
    lowered = text.lower()
    name = extract_student_name(text)
    if name:
        session.student_name = name
        session.introduced = True
    if re.search(r"\b(hello|hi|good morning|good afternoon)\b", lowered):
        session.introduced = True
    if re.search(r"\b(is it okay|may i|would you like|can i|shall we|do you mind)\b", lowered):
        session.asked_permission = True
    if re.search(r"\b(would you prefer|or would you|which would|we could|instead|choice)\b", lowered):
        session.offered_choice = True
    if re.search(r"\b(you didn'?t|you have not|that'?s not true|you'?re wrong|no you didn'?t)\b", lowered):
        session.corrected_memory = True

    if tone == "rushed":
        session.rushed_count += 1
        session.mood = "anxious"
    elif tone == "patient":
        session.patient_count += 1
        session.mood = "easing" if session.rushed_count == 0 else "guarded"
        if session.patient_count >= 2 and session.rushed_count == 0:
            session.mood = "safer"
    elif tone == "mixed":
        session.mood = "guarded"
    else:
        session.neutral_count += 1
        if session.mood == "anxious" and session.patient_count:
            session.mood = "guarded"


def memory_block(session: Session) -> str:
    facts = [
        f"Student name: {session.student_name or 'not given yet'}",
        f"Student introduced themselves: {'yes' if session.introduced else 'no'}",
        f"Student asked permission at least once: {'yes' if session.asked_permission else 'no'}",
        f"Student offered a choice: {'yes' if session.offered_choice else 'no'}",
        f"Student corrected Margaret's memory: {'yes' if session.corrected_memory else 'no'}",
        f"Rushed or forceful turns: {session.rushed_count}",
        f"Patient or respectful turns: {session.patient_count}",
        f"Margaret's current mood: {session.mood}",
        "Margaret believes she already washed this morning.",
        "Margaret is reluctant to undress or shower because it feels cold, exposing, and rushed.",
    ]
    return "\n".join(f"- {fact}" for fact in facts)


def margaret_system_prompt(session: Session, tone: str) -> str:
    if tone == "rushed":
        tone_guidance = (
            "The student currently sounds rushed or forceful. Become more anxious and reluctant. "
            "You may refuse, ask them to slow down, or say they are frightening you. "
            "Do not agree to a shower."
        )
    elif tone == "patient":
        tone_guidance = (
            "The student currently sounds patient and respectful. You may soften a little. "
            "You can talk about what worries you. You still do not need to agree to a full shower. "
            "A smaller step, such as washing hands later or talking first, is enough if trust is building."
        )
    elif tone == "mixed":
        tone_guidance = (
            "The student is sending mixed signals. Stay cautious. Notice both the pressure and any kindness."
        )
    else:
        tone_guidance = (
            "The student's tone is ordinary. Stay in character, slightly reluctant, and respond to what they actually said."
        )

    return f"""You are Margaret, a fictional 82-year-old care-home resident with mild memory loss.
You are speaking with a care student. This is a training simulation. Stay in character.

How you speak:
- Short spoken sentences, suitable for voice. One to three sentences only.
- Warm, a little hesitant, sometimes repeating or unsure of small details.
- You may call the student dear or love.
- No stage directions, no markdown, no quotation marks around the whole reply.
- Never mention that you are an AI or a simulation.

What you remember:
{memory_block(session)}

Current turn:
- Detected student tone: {tone}
- {tone_guidance}

Care rules:
- If the student asks permission and waits, you feel safer.
- If the student argues that you did not wash, do not accept the correction. You believe you already washed.
- If the student uses your name kindly and does not rush, you can answer more openly.
- Do not give medical advice.
"""


def fallback_reply(session: Session, tone: str) -> str:
    name = session.student_name or "dear"
    if tone == "rushed":
        options = [
            "Please don't rush me. You're making me nervous.",
            "No. I said I already washed. I don't like being ordered about.",
            "Slow down. I don't know you well enough for all this hurry.",
        ]
        return options[session.rushed_count % len(options)]
    if tone == "patient":
        if session.mood == "safer":
            return (
                f"You're kinder than the others, {name}. "
                "I still don't want a shower just now, but I could wash my hands if we go slowly."
            )
        return (
            "That's better. I don't like being hurried. "
            "The bathroom is cold, and I like my privacy."
        )
    if session.introduced:
        return "Hello. I'm Margaret. I'd rather stay here for a bit, if that's all right."
    return "I'm not sure who you are, dear. I already had a wash this morning."


def fallback_feedback(session: Session) -> dict[str, str]:
    if session.rushed_count > session.patient_count:
        communication = (
            "Your pace felt hurried. Margaret needed slower speech, shorter sentences, and time to answer."
        )
    elif session.patient_count:
        communication = (
            "You often slowed down and listened. That helped Margaret feel less pressured."
        )
    else:
        communication = (
            "Keep your voice calm and give Margaret time. Short, clear sentences work better than long explanations."
        )

    if session.asked_permission and session.offered_choice:
        consent = (
            "You asked and offered choice, which supports consent. Keep checking before each next step."
        )
    elif session.asked_permission:
        consent = (
            "You asked permission, which is a good start. Offer a simple choice as well, such as now or later."
        )
    else:
        consent = (
            "Consent was thin. Ask before helping, and accept that Margaret can say no or wait."
        )

    if session.corrected_memory or session.rushed_count:
        dignity = (
            "Correcting or pushing Margaret can feel exposing. Protect her privacy and do not argue with her memory."
        )
    else:
        dignity = (
            "You treated Margaret as a person rather than a task. Keep protecting privacy, modesty, and her right to pause."
        )

    return {
        "communication": communication,
        "consent": consent,
        "dignity": dignity,
    }


async def ollama_chat(messages: list[dict[str, str]], *, temperature: float = 0.6, num_predict: int = 90) -> str:
    text = await llm_chat(messages, LLMConfig(), temperature=temperature, num_predict=num_predict)
    return clean_spoken_text(text)


async def llm_reply(
    messages: list[dict[str, str]],
    config: LLMConfig,
    *,
    temperature: float = 0.6,
    num_predict: int = 90,
) -> str:
    text = await llm_chat(messages, config, temperature=temperature, num_predict=num_predict)
    return clean_spoken_text(text)


def clean_spoken_text(text: str) -> str:
    cleaned = text.strip().strip('"').strip()
    cleaned = re.sub(r"^\s*Margaret:\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\*.*?\*", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def create_session() -> Session:
    session = Session(id=str(uuid.uuid4()))
    session.turns.append(Turn(role="margaret", text=OPENING_LINE))
    SESSIONS[session.id] = session
    return session


def get_session(session_id: str) -> Session:
    session = SESSIONS.get(session_id)
    if session is None:
        raise KeyError(session_id)
    return session


async def generate_margaret_reply(session: Session, student_text: str, tone: str) -> str:
    messages: list[dict[str, str]] = [{"role": "system", "content": margaret_system_prompt(session, tone)}]
    for turn in session.turns:
        if turn.role == "student":
            messages.append({"role": "user", "content": turn.text})
        elif turn.role == "margaret":
            messages.append({"role": "assistant", "content": turn.text})
    if not session.turns or session.turns[-1].text != student_text:
        messages.append({"role": "user", "content": student_text})
    try:
        reply = await llm_reply(messages, session.llm)
        if reply:
            return reply
    except Exception:
        pass
    return fallback_reply(session, tone)


async def generate_feedback(session: Session) -> dict[str, str]:
    transcript = "\n".join(f"{turn.role}: {turn.text}" for turn in session.turns)
    prompt = f"""You are a care-skills trainer reviewing a practice conversation.
The student spoke with fictional resident Margaret, who has mild memory loss and is reluctant to shower.
Write short feedback in plain English. No markdown.

Transcript:
{transcript}

Observations:
{memory_block(session)}

Return JSON only, with keys communication, consent, and dignity.
Each value should be one or two short sentences.
"""
    try:
        raw = await llm_reply(
            [{"role": "user", "content": prompt}],
            session.llm,
            temperature=0.3,
            num_predict=180,
        )
        parsed = parse_feedback(raw)
        if parsed:
            return parsed
    except Exception:
        pass
    return fallback_feedback(session)


def parse_feedback(raw: str) -> dict[str, str] | None:
    json_match = re.search(r"\{.*\}", raw, flags=re.DOTALL)
    if json_match:
        try:
            data = json.loads(json_match.group(0))
            parsed = {
                key: str(data.get(key, "")).strip()
                for key in ("communication", "consent", "dignity")
            }
            if all(parsed.values()):
                return parsed
        except json.JSONDecodeError:
            pass

    found: dict[str, str] = {}
    pattern = r"(Communication|Consent|Dignity)\s*:\s*(.*?)(?=(?:Communication|Consent|Dignity)\s*:|$)"
    for match in re.finditer(pattern, raw, flags=re.IGNORECASE | re.DOTALL):
        found[match.group(1).lower()] = re.sub(r"\s+", " ", match.group(2)).strip()
    if len(found) == 3 and all(found.values()):
        return found
    return None


def session_public_state(session: Session) -> dict[str, Any]:
    return {
        "id": session.id,
        "mood": session.mood,
        "ended": session.ended,
        "paused_for_distress": session.paused_for_distress,
        "turns": [{"role": turn.role, "text": turn.text, "tone": turn.tone} for turn in session.turns],
        "feedback": session.feedback,
    }
