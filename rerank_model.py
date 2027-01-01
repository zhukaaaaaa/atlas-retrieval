"""Install optional pinned multilingual cross-encoder assets."""
import hashlib
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

BASE = ("https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/"
        "resolve/1427fd652930e4ba29e8149678df786c240d8825/")
ROOT = Path("data/reranker")
FILES = {
    "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
    "onnx/model_quint8_avx2.onnx": "6c2513767fb63d008a4377bef7a7a3555433d9436342bb53e35a3a72ffc52d4b",
}


def valid(path, digest):
    if not path.is_file():
        return False
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == digest


def install(root=ROOT, base=BASE, files=FILES):
    import requests
    root.mkdir(parents=True, exist_ok=True)
    for name, digest in files.items():
        path = root / Path(name).name
        if valid(path, digest):
            continue
        with NamedTemporaryFile(dir=root, delete=False) as tmp:
            staged = Path(tmp.name)
        try:
            with requests.get(base + name, stream=True, timeout=120) as response:
                response.raise_for_status()
                with staged.open("wb") as f:
                    for chunk in response.iter_content(1024 * 1024):
                        f.write(chunk)
            if not valid(staged, digest):
                raise ValueError(f"Unexpected contents of {name}")
            os.replace(staged, path)
            print("Verified", path)
        finally:
            staged.unlink(missing_ok=True)


if __name__ == "__main__":
    install()
