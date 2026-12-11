"""Download the latest call recording from Twilio, named to match the latest transcript.

Usage: python fetch_recordings.py   (run after a call ends; Twilio needs ~10 s to finish the file)
"""

import glob
import os

import requests
from dotenv import load_dotenv
from twilio.rest import Client

load_dotenv()
sid, token = os.environ["TWILIO_ACCOUNT_SID"], os.environ["TWILIO_AUTH_TOKEN"]

transcript = max(glob.glob("reports/transcripts/*.txt"), key=os.path.getmtime)
path = "reports/audio/" + os.path.basename(transcript).replace(".txt", ".mp3")
if os.path.exists(path):
    raise SystemExit(f"Already have {path}")

recording = Client(sid, token).recordings.list(limit=1)[0]  # dual channel: office + patient
audio = requests.get(f"https://api.twilio.com{recording.uri.replace('.json', '.mp3')}", auth=(sid, token))
audio.raise_for_status()
os.makedirs("reports/audio", exist_ok=True)
with open(path, "wb") as f:
    f.write(audio.content)
print(f"Saved {path} ({recording.duration} s, {recording.channels} channels)")
