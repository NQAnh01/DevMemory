"""Download the two pinned E5 artifacts, never user content."""

import hashlib
import shutil
from pathlib import Path
from urllib.request import urlopen

BASE = "https://huggingface.co/Xenova/multilingual-e5-small/resolve/761b726dd34fb83930e26aab4e9ac3899aa1fa78/"
FILES = {
    "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
    "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
}


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as f:
        checksum = hashlib.sha256()
        for block in iter(lambda: f.read(1024 * 1024), b""):
            checksum.update(block)
        return checksum.hexdigest() == digest


if __name__ == "__main__":
    Path("models").mkdir(exist_ok=True)
    for name, digest in FILES.items():
        target = Path("models") / Path(name).name
        if not valid(target, digest):
            tmp = target.with_suffix(".part")
            print("Downloading", name, flush=True)
            with urlopen(BASE + name, timeout=180) as source, tmp.open("wb") as out:
                shutil.copyfileobj(source, out)
            if not valid(tmp, digest):
                raise ValueError(f"Invalid checksum for {name}")
            tmp.replace(target)
        print("Verified", target)
