# 🦖 Tyranitar Pi Assistant

A Raspberry Pi voice assistant running fully offline inside a 3D printed Tyranitar.

**Stack:** Ollama (Llama 3.2 3B) + faster-whisper + Piper TTS

---

## Hardware Required

| Part | Recommendation | Approx Cost |
|------|---------------|-------------|
| Raspberry Pi 4 (4GB) | Any retailer | ~$55 |
| MicroSD card (32GB+) | Samsung Endurance Pro | ~$12 |
| USB Microphone | Any USB mic | ~$15 |
| Powered speaker | 3.5mm aux or USB | ~$15 |
| USB-C power supply | Official Pi 4 PSU (3A) | ~$12 |
| Neodymium magnets | 6mm × 3mm, pack of 20 | ~$6 |

---

## Installation

### 1. Flash your SD card
Download **Raspberry Pi OS Lite (64-bit)** from:
https://www.raspberrypi.com/software/

Flash with Raspberry Pi Imager. In the imager settings, enable SSH and set your Wi-Fi credentials before flashing.

### 2. Boot and SSH in
```bash
ssh pi@raspberrypi.local
```

### 3. Copy project files to the Pi
From your computer:
```bash
scp install.sh tyranitar.py pi@raspberrypi.local:~/
```

### 4. Run the installer
```bash
chmod +x install.sh
./install.sh
```
The installer takes ~10–15 minutes (mostly model download).

---

## Running

### Manual (testing)
```bash
cd ~/tyranitar
source venv/bin/activate
python3 tyranitar.py
```

### As a service (auto-starts on boot)
```bash
sudo systemctl start tyranitar     # Start now
sudo systemctl status tyranitar    # Check status
journalctl -u tyranitar -f         # Watch live logs
sudo systemctl stop tyranitar      # Stop
```

---

## Configuration

Edit `~/tyranitar/config.json` to customize:

```json
{
    "model": "llama3.2:3b",
    "whisper_model": "base",
    "silence_threshold": 500,
    "silence_duration": 1.5,
    "system_prompt": "You are Tyranitar..."
}
```

### Tuning the microphone sensitivity
If Tyranitar triggers too easily (background noise) → **increase** `silence_threshold` (try 800–1200)  
If Tyranitar doesn't pick up your voice → **decrease** `silence_threshold` (try 200–400)

### Whisper model sizes (trade speed for accuracy)
| Model | RAM  | Speed on Pi 4 | Accuracy |
|-------|------|---------------|----------|
| `tiny`  | ~150MB | Fastest | OK |
| `base`  | ~300MB | Fast    | Good ✅ |
| `small` | ~500MB | Slow    | Better |

Default is `base` — good balance for the Pi 4.

---

## Troubleshooting

**No audio output:**
```bash
aplay -l                        # List audio devices
amixer sset 'PCM' 90%           # Set volume
```

**Microphone not detected:**
```bash
arecord -l                      # List input devices
```
If your USB mic isn't the default device, add to `~/.asoundrc`:
```
pcm.!default {
    type hw
    card 1        # Change to your mic's card number
}
```

**Ollama not running:**
```bash
sudo systemctl start ollama
sudo systemctl status ollama
```

**Model too slow:**  
Try `tinyllama:latest` in `config.json` for faster (but weaker) responses.

---

## Folder Structure

```
~/tyranitar/
├── tyranitar.py       ← Main assistant script
├── config.json        ← All settings live here
├── venv/              ← Python virtual environment
├── piper/             ← Piper TTS binary
└── voices/            ← Voice model files (.onnx)
```
