"""Fixed upstream URLs only. No buyer data is sent to model hosts."""

import hashlib
import os
import tempfile
from pathlib import Path

import requests

ROOT = Path(
    os.environ.get("LANDED_MODELS", Path(tempfile.gettempdir()) / "landed-vision")
)
CLIP = "https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/main/"
FILES = {
    "vision_model_quantized.onnx": (
        CLIP + "onnx/vision_model_quantized.onnx",
        "583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299",
    ),
}


def valid(name):
    p = ROOT / name
    if not p.is_file():
        return False
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == FILES[name][1]


def install():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name, (url, digest) in FILES.items():
        if valid(name):
            continue
        with tempfile.NamedTemporaryFile(dir=ROOT, delete=False) as tmp:
            path = Path(tmp.name)
        try:
            with (
                requests.get(url, stream=True, timeout=(6, 30)) as response,
                path.open("wb") as out,
            ):
                response.raise_for_status()
                for block in response.iter_content(1024**2):
                    if out.tell() + len(block) > 100_000_000:
                        raise ValueError("Oversized model")
                    out.write(block)
            with path.open("rb") as f:
                if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                    raise ValueError("Checksum mismatch: " + name)
            path.replace(ROOT / name)
        finally:
            path.unlink(missing_ok=True)


if __name__ == "__main__":
    install()
    print("Selected models verified in", ROOT)
