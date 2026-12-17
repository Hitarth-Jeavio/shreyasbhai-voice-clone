#!/bin/zsh
# Fresh install or repair for the VoiceTwin LiveKit demo.
set -eu
cd "${0:A:h}"
umask 077
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
export HF_HUB_DISABLE_TELEMETRY=1
[[ -x .venv-qwen/bin/python ]] || uv venv --python 3.11 .venv-qwen
uv pip sync --python .venv-qwen/bin/python requirements-qwen.txt
uv pip check --python .venv-qwen/bin/python
command -v livekit-server >/dev/null || brew install livekit
py=.venv-qwen/bin/python
"$py" -m scripts.mobile_sdk
"$py" -m scripts.whisper_ready
"$py" -c 'from app.qwen import REPO; from huggingface_hub import snapshot_download; snapshot_download(REPO)'
export HF_HUB_OFFLINE=1
[[ -f voices/reference.wav && -f voices/reference.txt ]] || {
    echo 'Enroll the authorized voice first: voices/reference.wav and its exact words in voices/reference.txt. See README.md.'
    exit 1
}
# Installs .venv-livekit-v2 on first run, then a no-key, no-call smoke check.
"./Start Call.command" --check
.venv-livekit-v2/bin/python -B -m unittest discover -s tests
echo "Setup complete. Open Start Call.command."
