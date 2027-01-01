from pathlib import Path
from rerank_model import install

MODELS = {
    "e5": ("Xenova/multilingual-e5-small", "761b726dd34fb83930e26aab4e9ac3899aa1fa78", {
        "tokenizer.json": "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
        "onnx/model_quantized.onnx": "f80102d3f2a1229f387d3c81909990d8945513e347b0eab049f7de3c6f98c193",
    }),
    "bge": ("onnx-community/bge-m3-ONNX", "25b9af8e87a38eb120cfe87125383677b9cd309e", {
        "tokenizer.json": "249df0778f236f6ece390de0de746838ef25b9d6954b68c2ee71249e0a9d8fd4",
        "onnx/model_quantized.onnx": "2237f770aad5c71bbc1fc2d361a57f9a37400574cc9eff32626f0cdb49234730",
    }),
}

if __name__ == "__main__":
    for name, (repo, revision, files) in MODELS.items():
        install(Path("data") / name, f"https://huggingface.co/{repo}/resolve/{revision}/", files)
