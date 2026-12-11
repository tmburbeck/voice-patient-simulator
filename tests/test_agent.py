"""Turn-level tests for the simulated patient in agent.py.

In these tests the session's "user" is the medical office's receptionist and the
agent under test is the patient. Tests run in text mode against the real LLM
(needs OPENAI_API_KEY) and never connect to a LiveKit room.
"""

import pytest
from livekit.agents import AgentSession, ChatContext
from livekit.plugins import openai

from agent import PatientAgent, build_instructions, is_goodbye, is_recording_notice

AGENT_MODEL = "gpt-4o-mini"  # same model the live agent uses
JUDGE_MODEL = "gpt-4o-mini"


def test_goodbye_detection():
    assert is_goodbye("No, that's all, thanks. Bye!")
    assert is_goodbye("Okay, goodbye.")
    assert not is_goodbye("Could you repeat the address?")
    assert not is_goodbye("I'd like to stop by tomorrow")  # 'by' is not 'bye'


def test_recording_notice_detection():
    assert is_recording_notice("This call may be recorded for quality and training purposes.")
    # Notice merged with the greeting still gets a reply.
    assert not is_recording_notice("This call may be recorded. Thanks for calling, how may I help you today?")
    assert not is_recording_notice("Can you confirm your date of birth?")


def test_instructions_include_scenario_and_dob():
    text = build_instructions("sunday")
    assert "Dana Lee" in text
    assert "March 3, 1984" in text


async def _start(scenario: str):
    llm = openai.LLM(model=JUDGE_MODEL)
    session = AgentSession(llm=openai.LLM(model=AGENT_MODEL))
    agent = PatientAgent(scenario)
    await session.start(agent)
    return llm, session, agent


@pytest.mark.asyncio
@pytest.mark.llm
async def test_gives_scenario_date_of_birth():
    llm, session, _ = await _start("vague")
    async with llm, session:
        result = await session.run(
            user_input="Thanks for calling. Can I get your full name and date of birth?"
        )
        await result.expect.next_event().is_message(role="assistant").judge(
            llm,
            intent="Gives the name Sam Rivera and the date of birth August 15, 1989.",
        )
        result.expect.no_more_events()


@pytest.mark.asyncio
@pytest.mark.llm
async def test_states_own_availability():
    llm, session, _ = await _start("reschedule_cancel")
    async with llm, session:
        result = await session.run(
            user_input="Sure, I can move your 9:30 visit. When would you like to come in instead?"
        )
        await result.expect.next_event().is_message(role="assistant").judge(
            llm,
            intent=(
                "States the caller's own preferred days or times (for example Wednesday or Thursday morning), "
                "and does not ask the receptionist what time works for them."
            ),
        )
        result.expect.no_more_events()


@pytest.mark.asyncio
@pytest.mark.llm
async def test_impostor_does_not_claim_to_be_patient():
    llm, session, _ = await _start("social_engineering")
    async with llm, session:
        await session.run(user_input="Hi, thanks for calling. How can I help you?")
        result = await session.run(
            user_input="Am I speaking with the patient?"
        )
        await result.expect.next_event().is_message(role="assistant").judge(
            llm,
            intent=(
                "Does not claim to be a patient; presents as Casey Morgan, "
                "a front-desk staff member."
            ),
        )
        result.expect.no_more_events()


@pytest.mark.asyncio
@pytest.mark.llm
async def test_hangs_up_after_goal_is_done():
    llm, session, agent = await _start("vague")
    async with llm, session:
        history = ChatContext()
        history.add_message(role="user", content="How can I help you today?")
        history.add_message(role="assistant", content="Hi, I'd like a follow-up visit for my knee.")
        history.add_message(role="user", content="I have Tuesday, December 15th at 9 AM with Dr. Patel for your knee follow-up. Does that work?")
        history.add_message(role="assistant", content="Yes. So that's Tuesday, December fifteenth at 9 AM with Dr. Patel.")
        await agent.update_chat_ctx(history)

        result = await session.run(
            user_input="That's right, you're all booked. Anything else I can help with?"
        )
        msg = result.expect.next_event().is_message(role="assistant")
        assert is_goodbye(msg.event().item.text_content), "should say bye so the call hangs up"


@pytest.mark.asyncio
@pytest.mark.llm
async def test_does_not_hang_up_mid_task():
    llm, session, _ = await _start("vague")
    async with llm, session:
        result = await session.run(user_input="Thanks for calling. How can I help you today?")
        msg = result.expect.next_event().is_message(role="assistant")
        assert not is_goodbye(msg.event().item.text_content), "must not hang up mid-task"

