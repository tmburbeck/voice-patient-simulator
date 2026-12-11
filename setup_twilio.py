import json
import os

from dotenv import load_dotenv
from twilio.base.exceptions import TwilioRestException
from twilio.rest import Client

load_dotenv()
env = os.environ

client = Client(env["TWILIO_ACCOUNT_SID"], env["TWILIO_AUTH_TOKEN"])
domain = f"{env['TERMINATION_PREFIX']}.pstn.twilio.com"

# 1. Find the trunk
trunks = [t for t in client.trunking.v1.trunks.list() if t.friendly_name == env["TRUNK_NAME"]]
if not trunks:
    raise SystemExit(f"No trunk named {env['TRUNK_NAME']!r} found")
trunk = trunks[0]
print("Trunk:", trunk.sid)

# 2. Set the termination SIP URI
trunk = client.trunking.v1.trunks(trunk.sid).update(domain_name=domain)
print("Termination URI:", trunk.domain_name)

# 3. Reuse the credential list if it exists, otherwise create it
existing = [c for c in client.sip.credential_lists.list() if c.friendly_name == "livekit-creds"]
cred_list = existing[0] if existing else client.sip.credential_lists.create(friendly_name="livekit-creds")
print("Credential list:", cred_list.sid)

# 4. Make sure the username exists with the password from .env
creds = client.sip.credential_lists(cred_list.sid).credentials
match = [c for c in creds.list() if c.username == env["SIP_USERNAME"]]
if match:
    creds(match[0].sid).update(password=env["SIP_PASSWORD"])
    print("Credential updated")
else:
    creds.create(username=env["SIP_USERNAME"], password=env["SIP_PASSWORD"])
    print("Credential created")

# 5. Attach the list to the trunk (ignore if already attached)
try:
    client.trunking.v1.trunks(trunk.sid).credentials_lists.create(
        credential_list_sid=cred_list.sid
    )
    print("Credential list attached")
except TwilioRestException as e:
    print("Credential list attach skipped:", e.msg)

# 6. Attach the phone number (ignore if already attached)
numbers = client.incoming_phone_numbers.list(phone_number=env["TWILIO_NUMBER"])
if not numbers:
    raise SystemExit(f"{env['TWILIO_NUMBER']} not found in this account")
try:
    client.trunking.v1.trunks(trunk.sid).phone_numbers.create(
        phone_number_sid=numbers[0].sid
    )
    print("Number attached:", env["TWILIO_NUMBER"])
except TwilioRestException as e:
    print("Number attach skipped:", e.msg)

# 7. Write the LiveKit trunk file (no password in it)
with open("outbound-trunk.json", "w") as f:
    json.dump(
        {
            "trunk": {
                "name": "patient-caller-outbound",
                "address": domain,
                "numbers": [env["TWILIO_NUMBER"]],
            }
        },
        f,
        indent=2,
    )
print("Wrote outbound-trunk.json")