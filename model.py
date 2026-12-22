from pathlib import Path
import hashlib
import requests

files = {
    'tokenizer.json': 'b60b6b43406a48bf3638526314f3d232d97058bc93472ff2de930d43686fa441',
    'onnx/model_quantized.onnx': '66fc00f5f29afcaff34092e1bdd20008ca3918265a82fb9695a551e510cc4ebc'
}
base = 'https://huggingface.co/Xenova/paraphrase-multilingual-MiniLM-L12-v2/resolve/main/'
Path('data').mkdir(exist_ok=True)
for name, digest in files.items():
    path = Path('data') / Path(name).name
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == digest:
        continue
    response = requests.get(base + name, timeout=120)
    response.raise_for_status()
    if hashlib.sha256(response.content).hexdigest() != digest:
        raise ValueError(f'Unexpected model asset: {name}')
    path.write_bytes(response.content)
