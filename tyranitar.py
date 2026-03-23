#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════╗
║           Tyranitar Pi Voice Assistant               ║
║                                                      ║
║  Flow: mic → Whisper STT → Ollama LLM → Piper TTS   ║
╚══════════════════════════════════════════════════════╝
"""

import json
import os
import sys
import time
import tempfile
import subprocess
import threading
import requests
import numpy as np
import sounddevice as sd
import scipy.io.wavfile as wav
from pathlib import Path
from faster_whisper import WhisperModel

# ── Load config ────────────────────────────────────────────────
CONFIG_PATH = Path(__file__).parent / "config.json"

with open(CONFIG_PATH) as f:
    config = json.load(f)

MODEL          = config["model"]
OLLAMA_URL     = config["ollama_url"]
PIPER_BINARY   = config["piper_binary"]
VOICE_MODEL    = config["voice_model"]
WHISPER_MODEL  = config["whisper_model"]
SILENCE_THRESH = config["silence_threshold"]   # RMS threshold to detect silence
SILENCE_DUR    = config["silence_duration"]    # Seconds of silence before stopping
SAMPLE_RATE    = config["sample_rate"]
SYSTEM_PROMPT  = config["system_prompt"]

# ── Conversation history (keeps context across turns) ──────────
conversation_history = []

# ── Load Whisper model once at startup ─────────────────────────
print("[Tyranitar] Loading Whisper model... ", end="", flush=True)
whisper = WhisperModel(
    WHISPER_MODEL,
    device="cpu",
    compute_type="int8"   # int8 is fastest on Pi CPU
)
print("ready.")


# ══════════════════════════════════════════════════════════════
#  AUDIO RECORDING
#  Uses voice activity detection — starts on sound,
#  stops after SILENCE_DUR seconds of quiet.
# ══════════════════════════════════════════════════════════════

def record_until_silence() -> np.ndarray:
    """
    Records audio from the default input device.
    Waits for speech to begin, then stops after silence.
    Returns audio as a numpy array.
    """
    chunk_size   = int(SAMPLE_RATE * 0.1)   # 100ms chunks
    audio_chunks = []
    silent_chunks = 0
    silence_limit = int(SILENCE_DUR / 0.1)  # How many silent chunks = done
    speech_started = False

    print("[Tyranitar] Listening... (speak now)")

    with sd.InputStream(samplerate=SAMPLE_RATE, channels=1,
                        dtype='int16', blocksize=chunk_size) as stream:
        while True:
            chunk, _ = stream.read(chunk_size)
            rms = np.sqrt(np.mean(chunk.astype(np.float32) ** 2))

            if not speech_started:
                if rms > SILENCE_THRESH:
                    speech_started = True
                    print("[Tyranitar] Recording...", end=" ", flush=True)
                    audio_chunks.append(chunk)
            else:
                audio_chunks.append(chunk)
                if rms < SILENCE_THRESH:
                    silent_chunks += 1
                    if silent_chunks >= silence_limit:
                        print("done.")
                        break
                else:
                    silent_chunks = 0  # Reset on any sound

    return np.concatenate(audio_chunks, axis=0)


def save_audio_to_tempfile(audio: np.ndarray) -> str:
    """Saves audio numpy array to a temporary WAV file."""
    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    wav.write(tmp.name, SAMPLE_RATE, audio)
    return tmp.name


# ══════════════════════════════════════════════════════════════
#  SPEECH TO TEXT  (faster-whisper)
# ══════════════════════════════════════════════════════════════

def transcribe(audio_path: str) -> str:
    """Transcribes a WAV file using faster-whisper."""
    segments, _ = whisper.transcribe(
        audio_path,
        language="en",
        beam_size=1,     # Faster on Pi
        vad_filter=True  # Skip silent parts
    )
    text = " ".join(seg.text for seg in segments).strip()
    return text


# ══════════════════════════════════════════════════════════════
#  LLM  (Ollama)
# ══════════════════════════════════════════════════════════════

def ask_ollama(user_text: str) -> str:
    """
    Sends user text to Ollama with full conversation history.
    Returns the model's response as a string.
    """
    conversation_history.append({
        "role": "user",
        "content": user_text
    })

    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT}
        ] + conversation_history,
        "stream": False
    }

    try:
        resp = requests.post(
            f"{OLLAMA_URL}/api/chat",
            json=payload,
            timeout=60
        )
        resp.raise_for_status()
        reply = resp.json()["message"]["content"]
        conversation_history.append({
            "role": "assistant",
            "content": reply
        })
        return reply

    except requests.exceptions.ConnectionError:
        return "I cannot connect to my brain right now. Make sure Ollama is running."
    except requests.exceptions.Timeout:
        return "That took too long to think about. Try asking something simpler."
    except Exception as e:
        return f"Something went wrong: {str(e)}"


# ══════════════════════════════════════════════════════════════
#  TEXT TO SPEECH  (Piper)
# ══════════════════════════════════════════════════════════════

def speak(text: str):
    """
    Converts text to speech using Piper TTS and plays it
    through the default audio output (3.5mm or USB speaker).
    """
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
        output_path = tmp.name

    try:
        # Pipe text into Piper, output to WAV
        piper_proc = subprocess.run(
            [
                PIPER_BINARY,
                "--model", VOICE_MODEL,
                "--output_file", output_path
            ],
            input=text.encode("utf-8"),
            capture_output=True
        )

        if piper_proc.returncode != 0:
            print(f"[Piper error] {piper_proc.stderr.decode()}")
            return

        # Play the WAV file
        subprocess.run(
            ["aplay", "-q", output_path],
            check=True
        )

    finally:
        os.unlink(output_path)


# ══════════════════════════════════════════════════════════════
#  MAIN LOOP
# ══════════════════════════════════════════════════════════════

def check_ollama_ready() -> bool:
    """Waits for Ollama to be reachable before starting."""
    print("[Tyranitar] Waiting for Ollama...", end=" ", flush=True)
    for _ in range(30):  # Try for 30 seconds
        try:
            resp = requests.get(f"{OLLAMA_URL}/api/tags", timeout=2)
            if resp.status_code == 200:
                print("ready.")
                return True
        except Exception:
            time.sleep(1)
    print("FAILED. Is Ollama running?")
    return False


def main():
    print("\n╔══════════════════════════════════════╗")
    print("║      Tyranitar is waking up...       ║")
    print("╚══════════════════════════════════════╝\n")

    if not check_ollama_ready():
        sys.exit(1)

    # Announce startup
    speak("Tyranitar has awoken. Ask me anything.")

    print("\n[Tyranitar] Ready. Press Ctrl+C to stop.\n")
    print("─" * 42)

    while True:
        try:
            # 1. Record from mic
            audio = record_until_silence()

            # 2. Save to temp file
            audio_path = save_audio_to_tempfile(audio)

            # 3. Transcribe
            print("[Tyranitar] Transcribing...", end=" ", flush=True)
            user_text = transcribe(audio_path)
            os.unlink(audio_path)

            if not user_text:
                print("(nothing heard, listening again)")
                continue

            print(f"heard: \"{user_text}\"")

            # 4. Ask LLM
            print("[Tyranitar] Thinking...", end=" ", flush=True)
            response = ask_ollama(user_text)
            print(f"response: \"{response[:80]}{'...' if len(response) > 80 else ''}\"")

            # 5. Speak response
            print("[Tyranitar] Speaking...")
            speak(response)

            print("─" * 42)

        except KeyboardInterrupt:
            print("\n[Tyranitar] Returning to sleep. Goodbye.")
            speak("Tyranitar returns to slumber.")
            sys.exit(0)

        except Exception as e:
            print(f"[Error] {e}")
            time.sleep(1)
            continue


if __name__ == "__main__":
    main()
