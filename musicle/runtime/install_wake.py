"""Install only the ONNX components used by Musicle's local wake listener."""
from pathlib import Path
import openwakeword
import requests

def install():
    import tarfile,io
    from assets import HOME
    import sentencepiece as sp
    kws=HOME / "wake"
    kws.mkdir(exist_ok=True,parents=True)
    if not (kws / "keywords.txt").exists():
        name="sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
        response=requests.get("https://github.com/k2-fsa/sherpa-onnx/releases/download/kws-models/"+name+".tar.bz2",timeout=90)
        response.raise_for_status()
        with tarfile.open(fileobj=io.BytesIO(response.content),mode="r:bz2") as archive:
            for model in ("encoder","decoder","joiner","tokens.txt","bpe.model"):
                file=model if "." in model else model+"-epoch-12-avg-2-chunk-16-left-64.onnx"
                (kws / model).write_bytes(archive.extractfile(name+"/"+file).read())
        bpe=sp.SentencePieceProcessor(model_file=str(kws/"bpe.model"))
        lines=[" ".join(bpe.encode(word,out_type=str))+" @"+word.replace(" ","_") for word in ("HI JARVIS","HEY JARVIS")]
        (kws/"keywords.txt").write_text("\n".join(lines)+"\n",encoding="utf8")
    dest = Path(openwakeword.__file__).parent / "resources/models"
    dest.mkdir(exist_ok=True, parents=True)
    for name in ("embedding_model", "melspectrogram", "silero_vad", "hey_jarvis_v0.1"):
        path = dest / (name + ".onnx")
        if not path.exists():
            res = requests.get("https://github.com/dscripka/openWakeWord/releases/download/v0.5.1/" + path.name, timeout=60)
            res.raise_for_status()
            tmp = path.with_suffix(".download")
            tmp.write_bytes(res.content)
            tmp.replace(path)

if __name__ == "__main__":
    install()

