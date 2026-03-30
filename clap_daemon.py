#!/usr/bin/env python3
"""Clap-detection daemon that triggers actions on double-clap."""

import signal
import subprocess
import sys
import time
import logging
import os
from pathlib import Path

import numpy as np
import sounddevice as sd
import yaml

# --- Logging ---
log_dir = Path.home() / "Library" / "Logs"
log_dir.mkdir(parents=True, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(log_dir / "wake_up.log"),
        logging.StreamHandler(),
    ],
)
log = logging.getLogger("wake_up")

# --- Load config ---
CONFIG_PATH = Path(__file__).parent / "config.yaml"
with open(CONFIG_PATH) as f:
    config = yaml.safe_load(f)

det = config["detection"]
THRESHOLD = det["threshold"]
DEBOUNCE = det["debounce_seconds"]
DOUBLE_CLAP_WINDOW = det["double_clap_window"]
COOLDOWN = det["cooldown"]
SAMPLE_RATE = det["sample_rate"]
CHUNK_SIZE = det["chunk_size"]


def is_app_running(app_name: str) -> bool:
    """Check if a macOS GUI app has visible windows (not just background processes)."""
    script = f'''
    tell application "System Events"
        if (name of processes) contains "{app_name}" then
            tell process "{app_name}"
                if (count of windows) > 0 then
                    return "running"
                else
                    return "no_windows"
                end if
            end tell
        else
            return "not_running"
        end if
    end tell
    '''
    result = subprocess.run(["osascript", "-e", script], capture_output=True, text=True)
    return result.stdout.strip()


def is_app_frontmost(app_name: str) -> bool:
    """Check if a macOS app is the frontmost (focused) app."""
    result = subprocess.run(
        ["osascript", "-e",
         f'tell application "System Events" to name of first application process whose frontmost is true'],
        capture_output=True, text=True
    )
    return app_name.lower() in result.stdout.strip().lower()


def activate_app(app_name: str):
    """Bring app to focus, or launch it if not running."""
    state = is_app_running(app_name)
    if state == "running":
        if is_app_frontmost(app_name):
            log.info(f"{app_name} already focused, skipping")
            return
        log.info(f"Bringing {app_name} to focus")
        subprocess.run(
            ["osascript", "-e", f'tell application "{app_name}" to activate'],
        )
    else:
        log.info(f"Launching {app_name} (state: {state})")
        subprocess.run(["open", "-a", app_name])


def open_terminal_with_script(script: str):
    """Open Terminal with a command, or bring to focus if already running."""
    state = is_app_running("Terminal")
    if state == "running":
        if not is_app_frontmost("Terminal"):
            log.info("Bringing Terminal to focus")
            subprocess.run(
                ["osascript", "-e", 'tell application "Terminal" to activate'],
            )
        else:
            log.info("Terminal already focused, skipping")
    else:
        log.info(f"Opening Terminal with: {script}")
        subprocess.run(
            ["osascript", "-e",
             f'tell application "Terminal" to do script "{script}"'],
        )


def open_url(url: str):
    """Open a URL in the default browser."""
    log.info(f"Opening URL: {url}")
    subprocess.run(["open", url])


class ClapDetector:
    def __init__(self):
        self.clap_times: list[float] = []
        self.last_trigger = 0.0
        self.last_spike = 0.0
        self.url_opened = False
        self.actions = config["actions"]

    def audio_callback(self, indata, frames, time_info, status):
        if status:
            log.warning(f"Audio status: {status}")

        rms = float(np.sqrt(np.mean(indata ** 2)))
        now = time.time()

        if rms < THRESHOLD:
            return

        # Debounce: ignore spikes too close together (reverb)
        if now - self.last_spike < DEBOUNCE:
            return
        self.last_spike = now

        # Cooldown: ignore everything after a recent trigger
        if now - self.last_trigger < COOLDOWN:
            return

        log.debug(f"Spike detected: RMS={rms:.4f}")
        self.clap_times.append(now)

        # Prune old timestamps
        self.clap_times = [t for t in self.clap_times if now - t < DOUBLE_CLAP_WINDOW]

        if len(self.clap_times) >= 2:
            log.info("Double clap detected!")
            self.trigger("double_clap")
            self.clap_times.clear()
            self.last_trigger = now

    def trigger(self, pattern: str):
        actions = self.actions.get(pattern, [])
        for action in actions:
            try:
                if "app" in action and "script" in action:
                    open_terminal_with_script(action["script"])
                elif "app" in action:
                    activate_app(action["app"])
                elif "url" in action:
                    if not self.url_opened:
                        open_url(action["url"])
                        self.url_opened = True
                    else:
                        log.info("URL already opened, skipping")
            except Exception as e:
                log.error(f"Action failed: {action} — {e}")

    def run(self):
        log.info("Clap daemon starting...")
        log.info(f"Threshold: {THRESHOLD}, Window: {DOUBLE_CLAP_WINDOW}s, Cooldown: {COOLDOWN}s")

        while True:
            try:
                with sd.InputStream(
                    callback=self.audio_callback,
                    channels=1,
                    samplerate=SAMPLE_RATE,
                    blocksize=CHUNK_SIZE,
                    dtype="float32",
                ):
                    log.info("Listening for claps...")
                    while True:
                        time.sleep(1)
            except sd.PortAudioError as e:
                log.error(f"Audio device error: {e}. Retrying in 5s...")
                time.sleep(5)
            except Exception as e:
                log.error(f"Unexpected error: {e}. Retrying in 5s...")
                time.sleep(5)


def main():
    detector = ClapDetector()

    def handle_signal(sig, frame):
        log.info("Shutting down...")
        sys.exit(0)

    signal.signal(signal.SIGTERM, handle_signal)
    signal.signal(signal.SIGINT, handle_signal)

    detector.run()


if __name__ == "__main__":
    main()
