#!/bin/zsh
set -eu
cd "${0:A:h}"
umask 077
export PATH="/opt/homebrew/bin:$HOME/.local/bin:$PATH"
export UV_CACHE_DIR="$PWD/.uv-cache" HF_HUB_DISABLE_TELEMETRY=1 TOKENIZERS_PARALLELISM=false
export NUMBA_CACHE_DIR="$PWD/.uv-cache/numba" MPLCONFIGDIR="$PWD/.uv-cache/mpl"
export LIVE_DEBUG="${LIVE_DEBUG:-true}" VT_TRANSCRIPT="${VT_TRANSCRIPT:-1}"
export VT_RECORD_AUDIO="${VT_RECORD_AUDIO:-1}"
if [[ "$#" == 0 && "$VT_RECORD_AUDIO" == 1 ]]; then
    echo "Recording both sides locally in recordings/. Get everyone’s consent before answering."
fi
export VT_LAB_REPORT=0 NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
[[ "$#" == 0 || ( "$#" == 1 && "$1" == "--check" ) ]] || exit 2
envdir=.venv-livekit-v2
py="$envdir/bin/python"
req=requirements.txt
if [[ ! -x "$py" ]]; then uv venv --python 3.11 "$envdir"; fi
if ! cmp -s "$req" "$envdir/installed.txt"; then
    echo "Installing LiveKit Agents dependencies."
    uv pip install --python "$py" -r "$req"
    uv pip check --python "$py"
    cp "$req" "$envdir/installed.txt"
fi
export HF_HUB_OFFLINE=1
echo "VoiceTwin • transcript $VT_TRANSCRIPT • debug $LIVE_DEBUG"
exec "$py" -B -m app.main "$@"
