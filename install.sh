#!/bin/bash
# ============================================================
#  Tyranitar Pi Assistant — Full Installer
#  Tested on: Raspberry Pi OS Lite 64-bit (Pi 4, 4GB)
#  Installs: Ollama, Llama 3.2 3B, faster-whisper, Piper TTS
# ============================================================

set -e  # Exit immediately on any error

INSTALL_DIR="$HOME/tyranitar"
PIPER_DIR="$INSTALL_DIR/piper"
VOICE_DIR="$INSTALL_DIR/voices"
PIPER_VERSION="2023.11.14-2"
VOICE_NAME="en_US-lessac-medium"

echo ""
echo "╔══════════════════════════════════════╗"
echo "║   Tyranitar Pi Assistant Installer   ║"
echo "╚══════════════════════════════════════╝"
echo ""

# ── Step 1: System update & dependencies ──────────────────────
echo "[1/7] Updating system and installing dependencies..."
sudo apt-get update -qq
sudo apt-get install -y -qq \
    python3 python3-pip python3-venv \
    portaudio19-dev \
    libsndfile1 \
    ffmpeg \
    curl \
    wget \
    alsa-utils \
    aplay

# ── Step 2: Install Ollama ─────────────────────────────────────
echo "[2/7] Installing Ollama..."
if command -v ollama &> /dev/null; then
    echo "  → Ollama already installed, skipping."
else
    curl -fsSL https://ollama.com/install.sh | sh
    # Give Ollama service a moment to start
    sleep 3
fi

# ── Step 3: Pull the model ─────────────────────────────────────
echo "[3/7] Pulling Llama 3.2 3B model (this will take a few minutes)..."
ollama pull llama3.2:3b
echo "  → Model ready."

# ── Step 4: Create project directory & Python venv ────────────
echo "[4/7] Setting up project directory and Python environment..."
mkdir -p "$INSTALL_DIR" "$PIPER_DIR" "$VOICE_DIR"

python3 -m venv "$INSTALL_DIR/venv"
source "$INSTALL_DIR/venv/bin/activate"

pip install --upgrade pip -q
pip install -q \
    faster-whisper \
    sounddevice \
    scipy \
    numpy \
    requests

# ── Step 5: Install Piper TTS (ARM64 binary) ──────────────────
echo "[5/7] Installing Piper TTS..."
PIPER_TARBALL="piper_linux_aarch64.tar.gz"
PIPER_URL="https://github.com/rhasspy/piper/releases/download/${PIPER_VERSION}/${PIPER_TARBALL}"

if [ ! -f "$PIPER_DIR/piper" ]; then
    wget -q --show-progress -O "/tmp/$PIPER_TARBALL" "$PIPER_URL"
    tar -xzf "/tmp/$PIPER_TARBALL" -C "$PIPER_DIR" --strip-components=1
    rm "/tmp/$PIPER_TARBALL"
    chmod +x "$PIPER_DIR/piper"
    echo "  → Piper installed."
else
    echo "  → Piper already installed, skipping."
fi

# ── Step 6: Download voice model ──────────────────────────────
echo "[6/7] Downloading Piper voice model ($VOICE_NAME)..."
VOICE_BASE="https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/en/en_US/lessac/medium"

if [ ! -f "$VOICE_DIR/${VOICE_NAME}.onnx" ]; then
    wget -q --show-progress -O "$VOICE_DIR/${VOICE_NAME}.onnx" \
        "${VOICE_BASE}/${VOICE_NAME}.onnx"
    wget -q --show-progress -O "$VOICE_DIR/${VOICE_NAME}.onnx.json" \
        "${VOICE_BASE}/${VOICE_NAME}.onnx.json"
    echo "  → Voice model downloaded."
else
    echo "  → Voice model already present, skipping."
fi

# ── Step 7: Copy main script ───────────────────────────────────
echo "[7/7] Installing Tyranitar assistant script..."
cp "$(dirname "$0")/tyranitar.py" "$INSTALL_DIR/tyranitar.py"

# ── Write config file ──────────────────────────────────────────
cat > "$INSTALL_DIR/config.json" << EOF
{
    "model": "llama3.2:3b",
    "ollama_url": "http://localhost:11434",
    "piper_binary": "$PIPER_DIR/piper",
    "voice_model": "$VOICE_DIR/${VOICE_NAME}.onnx",
    "whisper_model": "base",
    "silence_threshold": 500,
    "silence_duration": 1.5,
    "sample_rate": 16000,
    "system_prompt": "You are Tyranitar, an ancient and powerful Pokémon who has awoken to answer questions. Keep your answers concise and conversational — you are speaking out loud. No markdown, no bullet points, just natural speech."
}
EOF

# ── Write systemd service ──────────────────────────────────────
cat > "/tmp/tyranitar.service" << EOF
[Unit]
Description=Tyranitar Pi Assistant
After=network.target sound.target ollama.service

[Service]
Type=simple
User=$USER
WorkingDirectory=$INSTALL_DIR
ExecStart=$INSTALL_DIR/venv/bin/python3 $INSTALL_DIR/tyranitar.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

sudo mv /tmp/tyranitar.service /etc/systemd/system/tyranitar.service
sudo systemctl daemon-reload
sudo systemctl enable tyranitar.service

echo ""
echo "╔══════════════════════════════════════╗"
echo "║         Installation Complete!       ║"
echo "╠══════════════════════════════════════╣"
echo "║                                      ║"
echo "║  To run manually:                    ║"
echo "║    cd ~/tyranitar                    ║"
echo "║    source venv/bin/activate          ║"
echo "║    python3 tyranitar.py              ║"
echo "║                                      ║"
echo "║  To start as a service:              ║"
echo "║    sudo systemctl start tyranitar    ║"
echo "║                                      ║"
echo "║  To check logs:                      ║"
echo "║    journalctl -u tyranitar -f        ║"
echo "║                                      ║"
echo "╚══════════════════════════════════════╝"
echo ""
