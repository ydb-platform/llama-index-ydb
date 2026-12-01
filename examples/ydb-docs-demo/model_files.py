"""Fetch the two pinned files needed for local E5 inference."""

import shutil
import tempfile
from pathlib import Path
from urllib.request import urlopen

MODEL_DIR = Path(__file__).resolve().parent / ".model"
REPO = "Xenova/multilingual-e5-small"
REVISION = "761b726dd34fb83930e26aab4e9ac3899aa1fa78"


def main():
    MODEL_DIR.mkdir(exist_ok=True)
    for filename in ("tokenizer.json", "onnx/model_quantized.onnx"):
        dest = MODEL_DIR / Path(filename).name
        if dest.exists():
            continue
        url = f"https://huggingface.co/{REPO}/resolve/{REVISION}/{filename}"
        with tempfile.NamedTemporaryFile(dir=MODEL_DIR, delete=False) as tmp:
            try:
                with urlopen(url, timeout=90) as response:
                    shutil.copyfileobj(response, tmp)
                tmp.close()
                Path(tmp.name).replace(dest)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
        print(dest.name, dest.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
