# Design decisions

These decisions were made while pair-programming with Claude and Claude Code. The reasoning below is what drove each
choice, including the constraints that forced some of them.

## 1. Pipeline mode (separate STT, LLM, TTS)

- **Chosen:** Deepgram for speech-to-text, OpenAI gpt-4o-mini for the model, Cartesia for text-to-speech.
- **Alternative:** a single speech-to-speech model.
- **Why:** pipeline mode was a project requirement. It also has real engineering benefits: each stage can be swapped
  independently, and the text between stages gives an exact transcript to log and test.
- **Trade-off:** three network hops add latency compared with a speech-to-speech model.

## 2. Explicit agent dispatch with scenario metadata

- **Chosen:** the agent is registered with a name (`patient-caller`) and dispatched explicitly, with the scenario passed as
  JSON metadata.
- **Alternative:** automatic dispatch into every new room, or one agent per scenario.
- **Why:** the bot should only join a call when asked, and one agent with a scenario parameter avoids duplicating code
  per scenario.
- **Trade-off:** one more step per call, since dispatch and dialing are two separate API calls.

## 3. Twilio SIP trunk with trunk-level recording

- **Chosen:** a Twilio Elastic SIP trunk behind a LiveKit outbound trunk, with dual-channel recording enabled on the trunk.
- **Alternative:** another carrier, or recording inside LiveKit.
- **Why:** trial accounts at both Twilio and Telnyx can only call verified numbers, so a funded account was needed.
  Twilio's trunk recording gives a two-channel file without writing recording code.
- **Trade-off:** the audio lives in Twilio, so it must be downloaded and backed up before the account is closed.

## 4. `end_call` tool plus a hard time limit

- **Chosen:** the model can call `end_call` when its goal is done, and a 300-second timer ends any call regardless.
- **Why:** the tool lets the bot hang up naturally once it has what it needed. The timer protects against loops
  (the receptionist and the bot repeating each other) that would otherwise run up the bill on a prepaid balance.
- **Trade-off:** a hard limit can cut off a call that is still productive, so it is generous relative to typical
  2-4 minute calls.

## 5. Prompt rules that came from real calls

Early calls showed the bot drifting off its goal, restating dates inconsistently, narrating stage directions, accepting
contradictions, and asking for the same thing over and over. Each became a rule: stay on the goal, repeat dates exactly,
challenge contradictions, no stage directions, and never ask for the same thing more than three times.

- **Why:** these were observed failures, so each rule maps to a transcript and not to a guess.
- **Trade-off:** more rules make the prompt longer and can interact in unexpected ways.

## 6. Fixed patient details and a matching persona

- **Chosen:** each persona has a fixed date of birth, and scenarios that need an existing record use the patient on file.
- **Why:** receptionist agents verify identity, and a persona that gives a different date of birth each time produces
  inconsistent calls. In one call a mismatched persona was blocked outright, so scenarios that need records use the
  matching one.
- **Trade-off:** fixed details mean less variety across runs.

## 7. Judge-based tests for model behavior

- **Chosen:** five tests run the patient agent against the real model and have a model judge whether the reply matches an
  intent, plus three offline tests for the deterministic helpers.
- **Why:** model output varies, so exact string matching would be brittle. A judge checks intent instead.
- **Limits:** the judge is a model, so it can be wrong. The tests check single turns, not full calls, and they run in
  text mode, so they cannot catch speech-recognition or timing problems on a real phone call. Tests that call a model
  are skipped without `OPENAI_API_KEY` so CI stays free and deterministic.
