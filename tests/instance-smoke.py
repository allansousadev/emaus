"""Smoke test against the current graphical session; opens two transient windows."""
import subprocess
import os
import signal
import sys
import time
from pathlib import Path

binary = Path(__file__).resolve().parents[1] / "target/release/rudra-rs"
first = subprocess.Popen([str(binary)], stderr=subprocess.PIPE, text=True, start_new_session=True)
second = None
try:
    time.sleep(1)
    if first.poll() is not None:
        raise RuntimeError(f"First instance exited: {first.stderr.read()}")
    second = subprocess.Popen([str(binary)], stderr=subprocess.PIPE, text=True, start_new_session=True)
    first.wait(timeout=5)
    time.sleep(0.5)
    if second.poll() is not None:
        raise RuntimeError(f"Replacement exited: {second.stderr.read()}")
    print("Replacement closed the first instance; the new instance remains open.")
finally:
    for process in (first, second):
        if process and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
