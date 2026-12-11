import os

import requests
from dotenv import load_dotenv
from twilio.rest import Client

load_dotenv()
sid, token = os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]
client = Client(sid, token)
trunk = [t for t in client.trunking.v1.trunks.list() if t.friendly_name == os.environ["TRUNK_NAME"]][0]

resp = requests.post(
    f"https://trunking.twilio.com/v1/Trunks/{trunk.sid}/Recording",
    auth=(sid, token),
    data={"Mode": "record-from-answer-dual", "Trim": "do-not-trim"},
)
print(resp.status_code, resp.text)
