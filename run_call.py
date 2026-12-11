"""One command per call: start the bot worker, place the call, wait for it to end, save the recording.

Usage: python run_call.py <scenario> [--test]     (--test dials MY_CELL instead of the target number)
"""

import asyncio
import glob
import os
import subprocess
import sys
import time

from place_call import TARGET, main as place_call
from scenarios import SCENARIOS

LOG = "worker.log"


def start_worker() -> subprocess.Popen:
    log = open(LOG, "w", encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    worker = subprocess.Popen([sys.executable, "agent.py", "dev"], stdout=log, stderr=subprocess.STDOUT, env=env)
    for _ in range(120):
        time.sleep(1)
        text = open(LOG, encoding="utf-8", errors="replace").read()
        if "registered worker" in text:
            return worker
        if worker.poll() is not None or "Traceback" in text:
            break
    worker.terminate()
    raise SystemExit(f"Worker failed to start; see {LOG}")


def wait_for_transcript(scenario: str, since: float, timeout: float = 420) -> str:
    end = time.time() + timeout
    while time.time() < end:
        new = [p for p in glob.glob(f"reports/transcripts/{scenario}-*.txt") if os.path.getmtime(p) > since]
        if new:
            return new[0]
        time.sleep(3)
    raise SystemExit("No transcript after the call; check worker.log")


if __name__ == "__main__":
    scenario = sys.argv[1] if len(sys.argv) > 1 else ""
    if scenario not in SCENARIOS:
        raise SystemExit(f"Usage: python run_call.py <scenario> [--test]\nScenarios: {', '.join(SCENARIOS)}")
    to = os.environ["MY_CELL"] if "--test" in sys.argv else TARGET

    worker = start_worker()
    try:
        started = time.time()
        asyncio.run(place_call(scenario, to))
        print("Transcript:", wait_for_transcript(scenario, started))
        time.sleep(15)  # Twilio finishes the recording a few seconds after hang-up
        subprocess.run([sys.executable, "fetch_recordings.py"], check=True)
    finally:
        worker.terminate()
