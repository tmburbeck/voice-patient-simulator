import asyncio
import json
import os
import sys
import uuid

from dotenv import load_dotenv
from livekit import api

load_dotenv()
TARGET = os.environ["TARGET_NUMBER"]  # number to call, set in .env


async def main(scenario: str, to: str):
    room = f"call-{scenario}-{uuid.uuid4().hex[:6]}"
    async with api.LiveKitAPI() as lk:
        await lk.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(
                agent_name="patient-caller",
                room=room,
                metadata=json.dumps({"scenario": scenario}),
            )
        )
        await lk.sip.create_sip_participant(
            api.CreateSIPParticipantRequest(
                sip_trunk_id=os.environ["TWILIO_SIP_TRUNK_ID"],
                sip_call_to=to,
                room_name=room,
                participant_identity="phone-callee",
                wait_until_answered=True,
            )
        )
        print(f"Call placed to {to} in room {room}")


if __name__ == "__main__":
    # `python place_call.py schedule` calls the target number.
    # `python place_call.py schedule --test` calls MY_CELL from .env instead.
    scenario = sys.argv[1]
    to = os.environ["MY_CELL"] if "--test" in sys.argv else TARGET
    asyncio.run(main(scenario, to))
