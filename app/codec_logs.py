"""Rate-limit repeating codec diagnostics forwarded by the LiveKit FFI."""

import logging
import re
from time import monotonic


class CodecWarnings(logging.Filter):
    def __init__(self):
        super().__init__()
        self.seen = {}
        self.suppressed = 0

    def filter(self, record):
        if record.levelno != logging.WARNING:
            return True
        message = record.getMessage()
        if not re.search(r"(?i)libwebrtc|webrtc|rtc_audio", message) or not re.search(
            r"(?i)codec|payload type|decoder|encoder", message
        ):
            return True
        if re.search(r"(?i)failed|fatal|error|disconnect|underrun|permission|timeout", message):
            return True
        now = monotonic()
        key = hash(message)
        if now - self.seen.get(key, float("-inf")) < 30:
            self.suppressed += 1
            return False
        if len(self.seen) >= 64:
            self.seen.pop(next(iter(self.seen)))
        self.seen[key] = now
        return True


codec_warnings = CodecWarnings()
