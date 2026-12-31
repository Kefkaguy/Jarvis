"""Frozen multilingual encoder used by the listener and ranking API. Run this file to download it."""

from lazy import Lazy
from functools import lru_cache
from assets import HOME

torch, F = Lazy("torch"), Lazy("torch.nn.functional")

REPO = "intfloat/multilingual-e5-small"
REVISION = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
FOLDER = HOME / "text"
FILES = ("config.json", "sentencepiece.bpe.model", "special_tokens_map.json", "tokenizer.json", "tokenizer_config.json",
         "model.safetensors")


def install():
    import requests
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name in FILES:
        target = FOLDER / name
        if target.exists():
            continue
        part = target.with_name(name + ".part")
        with requests.get(f"https://huggingface.co/{REPO}/resolve/{REVISION}/{name}", stream=True, timeout=90) as r:
            r.raise_for_status()
            with part.open("wb") as out:
                for block in r.iter_content(1 << 20):
                    out.write(block)
        part.replace(target)


@lru_cache(1)
def load():
    from transformers import AutoModel, AutoTokenizer

    path = FOLDER
    model = (
        AutoModel.from_pretrained(path, local_files_only=True, use_safetensors=True)
        .eval()
        .requires_grad_(False)
    )
    return model, AutoTokenizer.from_pretrained(path, local_files_only=True)


def text_vectors(strings, query=False):
    with torch.inference_mode():
        return vectors(strings, query)


def vectors(strings, query):
    model, tok = load()
    parts = []
    for start in range(0, len(strings), 24):
        batch = tok(
            [
                ("query: " if query else "passage: ") + x
                for x in strings[start : start + 24]
            ],
            padding=True,
            truncation=True,
            max_length=96,
            return_tensors="pt",
        )
        h = model(**batch).last_hidden_state
        mask = batch.attention_mask.unsqueeze(-1)
        parts.append(F.normalize((h * mask).sum(1) / mask.sum(1), dim=1))
    return torch.cat(parts)


if __name__ == "__main__":
    install()
    print(tuple(text_vectors(["ready"]).shape))
