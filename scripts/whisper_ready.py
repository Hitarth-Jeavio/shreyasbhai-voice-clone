"""Check both the config and actual MLX weights before using a cached snapshot."""

from pathlib import Path

from huggingface_hub import snapshot_download

REPO = "mlx-community/whisper-small-mlx"


def ready(folder):
    root = Path(folder)
    return (root / "config.json").is_file() and any(
        path.is_file() and path.stat().st_size > 0
        for path in (root / "weights.npz", root / "weights.safetensors")
    )


if __name__ == "__main__":
    try:
        complete = ready(snapshot_download(REPO, local_files_only=True))
    except OSError:
        complete = False
    if not complete:
        print("Downloading Whisper Small (~481 MB) over HTTPS…", flush=True)
        if not ready(snapshot_download(REPO)):
            raise SystemExit("Missing Whisper Small weights")
