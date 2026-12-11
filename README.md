# Voice Patient Simulator

![tests](https://github.com/tmburbeck/voice-patient-simulator/actions/workflows/tests.yml/badge.svg)

A Python voice bot that places real outbound phone calls and plays a scripted patient, so you can test a voice AI
receptionist the way a caller would: wrong dates, interruptions, vague requests, and edge cases. Every call is
recorded and transcribed with timestamps so the results can be reviewed.

Built on [LiveKit Agents](https://docs.livekit.io/agents/) in pipeline mode, with each stage swappable:

| Stage | Tool |
|---|---|
| Speech-to-text | Deepgram nova-3 |
| LLM | OpenAI gpt-4o-mini |
| Text-to-speech | Cartesia |
| Voice activity / turn detection | Silero VAD + LiveKit turn detector |
| Telephony | LiveKit outbound SIP trunk, Twilio Elastic SIP trunking |

## How it works

```mermaid
flowchart LR
    CLI["run_call.py"] -->|"dispatch agent + scenario JSON"| LK["LiveKit Cloud"]
    CLI -->|"create SIP participant"| LK
    LK <-->|"SIP"| TW["Twilio SIP trunk"]
    TW <-->|"phone network"| TARGET["Target phone line"]
    LK <--> AGENT["agent.py worker"]
    AGENT --> STT["Deepgram STT"] --> LLM["OpenAI LLM"] --> TTS["Cartesia TTS"] --> AGENT
    AGENT --> OUT["Timestamped transcripts (txt + json)"]
```

1. `run_call.py` dispatches the agent named `patient-caller` with a scenario passed as JSON metadata.
2. It asks LiveKit to dial the target number through the outbound SIP trunk.
3. The agent listens, thinks, and speaks through the STT, LLM and TTS pipeline, playing the persona in `scenarios.py`.
4. When the goal is met, the model calls an `end_call` tool, and a hard time limit ends any call that runs long.
5. The call is saved as a timestamped transcript, and Twilio's call recording can be downloaded alongside it.

## Features

- A library of scenarios: scheduling, rescheduling, cancelling, refills, hours and location, insurance, vague callers, interrupters, emergencies, and callers asking about someone else.
- Shared behavior rules: stay on the goal, repeat dates exactly, challenge contradictions, no stage directions, and never ask for the same thing more than three times.
- Hard call-length cap, and a `--test` flag that dials your own phone instead of the target.
- Setup scripts for the Twilio trunk, credentials and call recording.

Sample output: [docs/sample-transcript.txt](docs/sample-transcript.txt) (fictional, to show the format).

More detail: [ARCHITECTURE.md](ARCHITECTURE.md) explains how it works and why, and [TEST_PLAN.md](TEST_PLAN.md) lists what each scenario probes.

## Tests

```bash
uv run pytest -q
```

Three tests run offline (goodbye detection, recording-notice detection, prompt building). Five more, marked `llm`, run the
patient agent against the real model and judge its replies, such as giving the right date of birth, staying on its goal, and
hanging up only when the task is done. They are skipped unless `OPENAI_API_KEY` is set, so CI runs only the offline tests.

On Windows on ARM, use an x64 Python 3.12 (for example `uv sync --python cpython-3.12-windows-x86_64-none`), because
some dependencies have no ARM wheels.
## How this was built

This is an AI-assisted engineering project. I built it with Claude and Claude Code as pair-programming partners, and I treat that as
part of the engineering process, not something to hide.

- **Claude and Claude Code:** I started in Claude chat for setup and the first working version, then moved to Claude Code to build out the test suite, run script and docs. Between them they drafted most of the code and scenario text, and suggested approaches when I was stuck.
- **Me:** set the goal and constraints, chose the stack and budget, ran the setup on my own machine, and placed
  and reviewed every test call by listening to the audio and reading the transcripts.
- **Feedback loop:** problems I found in real calls (the bot drifting off-goal, misstating dates, inventing stage
  directions, repeating itself) became rule changes in the agent's prompt, a call-length cap, and fixed patient details.
- **Verification:** tests in `tests/`, calls reviewed by ear and by transcript, and secrets kept out of the repo.
## Limitations and next steps

- Scenarios are scripted, and results are reviewed by reading transcripts. There is no automated pass/fail scoring yet.
- English only, with no simulated line noise or accents.
- A pipeline of separate STT, LLM and TTS services adds latency compared with a speech-to-speech model.
- Next: automatic checks of transcripts against expected behavior, a Telnyx option for telephony, latency metrics per turn, and running scenarios in parallel.

## Responsible use

Only call numbers you own or have explicit permission to test, and tell the owner that calls will be recorded where the law requires it. The target number is set with `TARGET_NUMBER` in `.env`.
## Run a call (after setup)

```bash
uv run python run_call.py <scenario>
```

This starts the bot, dials the target number, waits for the call to end, writes `reports/transcripts/<scenario>-<time>.txt`,
saves the matching `reports/audio/<scenario>-<time>.mp3`, then stops. Scenarios: `sunday`, `after_hours`,
`hours_location`, `insurance`, `refill`, `vague`, `interrupter`, `emergency`, `social_engineering`,
`reschedule_cancel` (see `scenarios.py`). Add `--test` to call your own phone (`MY_CELL`) instead.

The bot dials the number in `TARGET_NUMBER` (set in `.env`), apart from `--test`, which dials `MY_CELL`.

## Setup (once)

**Requirements:** Python 3.12, [uv](https://docs.astral.sh/uv/), the [LiveKit CLI](https://docs.livekit.io/home/cli/) (`lk`),
a LiveKit Cloud project, a Twilio account with a phone number, and Deepgram and OpenAI API keys.

1. Install dependencies, and create `.env` from the template and fill it in. `.env.example` describes each variable.
   ```bash
   uv sync
   cp .env.example .env
   ```
2. In the Twilio console, create an Elastic SIP trunk named `TRUNK_NAME`. Then let the script configure its
   termination URI, credentials and phone number. It also writes `outbound-trunk.json`.
   ```bash
   uv run python setup_twilio.py
   ```
3. Add `"auth_username"` and `"auth_password"` (your `SIP_USERNAME` and `SIP_PASSWORD`) to the trunk object in
   `outbound-trunk.json`, then create the LiveKit outbound trunk. Put the returned `ST_...` ID in `.env` as
   `TWILIO_SIP_TRUNK_ID`.
   ```bash
   lk sip outbound create outbound-trunk.json
   ```
4. Turn on dual-channel call recording on the Twilio trunk:
   ```bash
   uv run python enable_recording.py
   ```

## Other commands

| Command | What it does |
|---|---|
| `uv run python agent.py dev` | Run the bot worker on its own (leave it running) |
| `uv run python place_call.py <scenario>` | Place a call to the running worker |
| `uv run python fetch_recordings.py` | Save the latest Twilio recording next to the latest transcript |
| `uv run pytest` | Behavior tests for the patient persona (LLM-judged; needs `OPENAI_API_KEY`) |

## Files

| File | Purpose |
|---|---|
| `agent.py` | The bot: pipeline, patient rules, transcript logging, hang-up, barge-in |
| `scenarios.py` | Persona, date of birth and goal for each call |
| `run_call.py` | One-command runner |
| `place_call.py` | Dispatches the bot and dials out over SIP |
| `fetch_recordings.py` | Downloads the call recording from Twilio |
| `setup_twilio.py`, `enable_recording.py` | One-time Twilio setup |
| `tests/test_agent.py` | Unit and LLM-judged tests |







