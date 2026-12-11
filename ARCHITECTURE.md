# Architecture

**How it works.** `place_call.py <scenario>` asks LiveKit Cloud to dispatch the bot into a new room, with the scenario
name attached. It then dials the test number through a LiveKit outbound SIP trunk connected to a Twilio Elastic SIP
trunk, so the office's agent joins the room as an ordinary phone participant. The bot (`agent.py`) is a LiveKit Agents
pipeline: Silero VAD and Deepgram **nova-3** streaming speech-to-text, then OpenAI **gpt-4o-mini** playing the
patient, then Cartesia **sonic-3.5** text-to-speech. Each scenario is a persona, a date of birth and a goal, added to
shared rules such as stay on your goal, repeat dates exactly, and challenge contradictions. Most personas share one
registered test patient, because the office verifies callers by caller ID plus date of birth. Twilio records both sides of
the trunk on separate channels, so the MP3 evidence comes from the carrier rather than from our own pipeline.
`fetch_recordings.py` names each recording to match its transcript.

**Why these choices.** I chose every component for low time-to-first-audio, because pauses are what make a phone
bot sound fake:
- **STT:** Deepgram streams and handles 8 kHz phone audio, names and numbers well. Whisper-style batch STT would add a second or more per turn.
- **LLM:** gpt-4o-mini has fast time-to-first-token, and a patient persona needs instruction-following, not deep reasoning. The behaviors that matter are pinned by LLM-judged pytest tests (`tests/`).
- **TTS:** Cartesia is among the lowest-latency TTS options. I run it through LiveKit Inference to use **expressive mode**, where the LLM tags each line with emotion and pacing, because the first calls sounded flat. It costs a little latency, since sentences are batched.
- **Telephony:** SIP into LiveKit, rather than Twilio Media Streams over a websocket, means LiveKit handles codecs, jitter and room state, and I write no audio plumbing.
- **Turn-taking:** VAD plus a 0.8 s endpointing delay. I raised it from 0.5 s after hearing the bot jump into the office agent's mid-answer pauses, accepting 0.3 s of extra latency for fewer talk-overs. A semantic turn-detector model is the obvious next step.
- **Interruptions:** a pipeline only speaks after the other side finishes, so prompting alone can't make the bot interrupt. The `interrupter` scenario uses code (`enable_barge_in`) that watches the office's speaking state and forces a short, uninterruptible line after 3 s of continuous speech.
- **Code over the LLM:** where reliability matters, code is in charge, not the model:
  - **Hang-up:** the bot hangs up 1.5 s after it says "bye", once the line has finished playing. Tests showed gpt-4o-mini skipped the hang-up tool, and on 3 of 9 real calls it never hung up.
  - **Recording notice:** the bot stays silent through the "this call may be recorded" notice, via `StopResponse`.
  - **Hard stop:** every call ends after 5 minutes.
- **Not measured yet:** I didn't instrument per-turn latency. The next step is logging LiveKit's per-turn metrics.

**What changed after listening to early calls:**

| Problem heard | Fix |
|---|---|
| Bot drifted from its task and looped on goodbyes | Stay-on-goal rule; deterministic hang-up |
| Repeated "December fourteenth" back as "4th" | Rule: repeat dates exactly as the office says them |
| Invented patients failed the office's identity check | Register one test patient and reuse it |
| An 11-minute call where the bot kept re-asking | Ask at most 3 times; 5-minute hard stop |
| Accepted "transfer you to support" straight away | Ask why and what the options are before accepting |
| Flat, robotic voice | Expressive TTS; casual phrasing in the prompt |
| Played along with appointments it never booked | Question it once, then return to the goal |
| Answered the recording notice; talked over the office's pauses | `StopResponse` on the notice; 0.8 s endpointing |
| Transcripts had garbled apostrophes on Windows | Write files as UTF-8 |
