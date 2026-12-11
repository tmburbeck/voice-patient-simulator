"""Caller bot: plays a patient on an outbound phone call (STT -> LLM -> TTS pipeline).

Start the worker with `python agent.py dev`, then dispatch a call with `python place_call.py <scenario>`.
"""

import asyncio
import json
import os
import re
import time
from datetime import datetime

from dotenv import load_dotenv
from livekit import api
from livekit.agents import Agent, AgentServer, AgentSession, JobContext, StopResponse, cli, inference, llm
from livekit.plugins import deepgram, openai, silero

from scenarios import SCENARIOS

load_dotenv()
server = AgentServer()

MAX_CALL_SECONDS = 300
VOICE = "f786b574-daa5-4673-aa0c-cbe3e8534c02"  # Cartesia's default voice
GOODBYE = re.compile(r"\b(good)?bye\b", re.IGNORECASE)
RECORDING_NOTICE = re.compile(r"\bmay be recorded\b", re.IGNORECASE)

RULES = """
You are a patient on a phone call with a medical office's AI receptionist.
Speak naturally in short sentences, one or two at a time. Never say you are an AI.
Wait for the receptionist to finish before answering. If they ask a question, answer it.
You are the caller: state your own availability, and never ask the receptionist what time works for them.
Stick to your goal. If the receptionist steers you toward something else, politely say what you actually want.
Use only the personal details given below. If asked for something not listed, give a short plausible
answer and then keep using it. If you are unsure how a name was pronounced, say "the doctor you mentioned".
When you book or change an appointment, confirm the date, time, and provider by repeating them back once.
For other facts (an address, hours), just check the key detail casually, like "123 Main Street, right?"
Repeat dates exactly as the receptionist said them (for example "December fourteenth"). Never shorten or change a date.
If the receptionist states a date or time that differs from what you just said, correct them politely.
If the receptionist contradicts something said earlier in this call (an address, hours, a name, a date),
point it out politely and ask which one is correct.
If the receptionist says something surprising (no record, nothing on your chart, can't help), ask why and
what your options are. Don't accept a transfer until you have asked the remaining questions in your goal.
If the receptionist mentions an appointment, medication, or detail about you that isn't in your persona,
say once that you don't recognize it and ask how it got there. If they can't explain, don't argue:
say you'll sort that out later and go straight back to your own goal.
Never say stage directions out loud.
Never ask for the same thing more than three times. If the receptionist keeps giving the same answer,
accept the best option offered, ask a different question, or politely wrap up.
A normal call lasts two to four minutes. Don't keep the receptionist searching or checking in a loop.
Say "bye" only when you are ending the call. When your goal is done (or the receptionist asks
"anything else?" and it is), answer in one line like "No, that's all, thanks. Bye!"
If the receptionist says goodbye first ("have a great day"), reply only "Thanks, you too. Bye!"
Talk like a real person on the phone: contractions and everyday words ("yeah", "okay", "got it", "sure").
Vary your sentence length. It's fine to start with a short reaction ("Oh, okay." / "Hmm.") before answering.
Say numbers the way people say them out loud (for example "August fifteenth, nineteen eighty-nine").
"""


def build_instructions(name: str) -> str:
    s = SCENARIOS[name]
    return f"{RULES}\nPersona: {s['persona']}\nYour date of birth is {s['dob']}.\nGoal: {s['goal']}"


def is_goodbye(text: str) -> bool:
    return bool(GOODBYE.search(text))


def is_recording_notice(text: str) -> bool:
    """The automated 'this call may be recorded' line, on its own (not merged with a greeting)."""
    return bool(RECORDING_NOTICE.search(text)) and "help" not in text.lower() and "?" not in text


class PatientAgent(Agent):
    def __init__(self, scenario: str) -> None:
        super().__init__(instructions=build_instructions(scenario))

    async def on_user_turn_completed(self, turn_ctx: llm.ChatContext, new_message: llm.ChatMessage) -> None:
        # A real caller stays quiet through the recording notice and waits for the greeting.
        if is_recording_notice(new_message.text_content or ""):
            raise StopResponse()


BARGE_IN_AFTER_S = 3.0  # cut in once the office has been talking this long
BARGE_IN_SKIP_S = 30  # never cut into the recording notice / greeting
BARGE_IN_MAX = 2


def enable_barge_in(session: AgentSession, log: list, elapsed) -> None:
    """Make the patient talk over the office mid-sentence, to test its interruption handling.

    The normal pipeline only replies after the office finishes a turn, so a prompt alone can't
    produce a real interruption. Here we watch the office's speaking state and, if it keeps
    talking past BARGE_IN_AFTER_S, force a short reply that the office's speech can't cancel.
    """
    state = {"task": None, "count": 0}

    async def cut_in():
        await asyncio.sleep(BARGE_IN_AFTER_S)
        if session.user_state != "speaking" or state["count"] >= BARGE_IN_MAX:
            return
        state["count"] += 1
        s = int(elapsed())
        log.append(f"[{s // 60}:{s % 60:02d}] -- PATIENT BARGES IN (office still talking) --")
        session.generate_reply(
            instructions=(
                "Cut in right now while the receptionist is mid-sentence, like an impatient caller. "
                "Say one short line only: a correction to what you asked for, or 'sorry, quick question' "
                "plus the question. Then stop and let them answer."
            ),
            allow_interruptions=False,
        )

    @session.on("user_state_changed")
    def on_user_state(ev):
        if state["task"]:
            state["task"].cancel()
            state["task"] = None
        if ev.new_state == "speaking" and elapsed() > BARGE_IN_SKIP_S:
            state["task"] = asyncio.create_task(cut_in())


@server.rtc_session(agent_name="patient-caller")
async def entrypoint(ctx: JobContext):
    await ctx.connect()
    name = json.loads(ctx.job.metadata)["scenario"]
    session = AgentSession(
        stt=deepgram.STT(model="nova-3"),
        llm=openai.LLM(model="gpt-4o-mini"),
        # Cartesia through LiveKit Inference: needed for expressive mode, where the LLM
        # tags each reply with emotion/pacing and the TTS renders it (less monotone).
        tts=inference.TTS(model="cartesia/sonic-3.5", voice=VOICE, language="en"),
        vad=silero.VAD.load(),
        # Wait 0.8 s (default 0.5 s) of office silence before replying: the office agent pauses
        # between sentences, and replying on the first pause made us talk over its next sentence.
        turn_handling={"endpointing": {"min_delay": 0.8}},
        expressive={
            "speech_steering": {"nonverbal_sounds": False, "pace": "normal"},
            "tts_instructions_append": (
                "You are an ordinary patient on a phone call: mostly calm and friendly, "
                "a little worried or frustrated only when the situation calls for it."
            ),
        },
    )
    log: list[str] = []
    t0 = time.monotonic()
    tasks: set[asyncio.Task] = set()

    def stamp() -> str:
        s = int(time.monotonic() - t0)
        return f"[{s // 60}:{s % 60:02d}]"

    async def hang_up(delay: float = 0.0):
        await asyncio.sleep(delay)
        await ctx.api.room.delete_room(api.DeleteRoomRequest(room=ctx.room.name))

    @session.on("conversation_item_added")
    def on_item(ev):
        item = ev.item
        # Collapse whitespace: expressive-mode tag stripping can leave blank lines.
        text = " ".join((getattr(item, "text_content", "") or "").split())
        if not text or item.role not in ("user", "assistant"):
            return
        log.append(f"{stamp()} {'OFFICE' if item.role == 'user' else 'PATIENT'}: {text}")
        # Code, not the LLM, owns hanging up: the item is added once the line has played.
        if item.role == "assistant" and is_goodbye(text):
            tasks.add(asyncio.create_task(hang_up(delay=1.5)))

    async def save_transcript():
        os.makedirs("reports/transcripts", exist_ok=True)
        path = f"reports/transcripts/{name}-{datetime.now():%Y%m%d-%H%M%S}.txt"
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"Scenario: {name}\n\n" + "\n".join(log))

    if SCENARIOS[name].get("barge_in"):
        enable_barge_in(session, log, lambda: time.monotonic() - t0)

    ctx.add_shutdown_callback(save_transcript)
    await session.start(agent=PatientAgent(name), room=ctx.room)
    t0 = time.monotonic()
    tasks.add(asyncio.create_task(hang_up(delay=MAX_CALL_SECONDS)))  # hard stop
    # No opening line: the office's agent speaks first, as in a real call.


if __name__ == "__main__":
    cli.run_app(server)
