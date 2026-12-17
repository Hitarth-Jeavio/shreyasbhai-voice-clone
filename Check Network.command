#!/bin/zsh
cd "${0:A:h}"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
.venv-livekit-v2/bin/python -m scripts.check_mobile
read -r "?Press Return to close."
