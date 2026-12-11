# Patient Caller

A voice bot that phones a medical office's AI receptionist, plays a patient, and records and transcribes the call to
find bugs. It's built on LiveKit Agents in pipeline mode: Deepgram speech-to-text, OpenAI gpt-4o-mini, and Cartesia
text-to-speech, dialing out over a Twilio SIP trunk.

- [ARCHITECTURE.md](ARCHITECTURE.md): how it works and why
- [TEST_PLAN.md](TEST_PLAN.md): what each scenario probes
- `reports/transcripts/*.txt` and `reports/audio/*.mp3`: the 10 calls, with matching names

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
