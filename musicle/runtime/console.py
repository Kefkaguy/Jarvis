"""Interactive client. No open microphone outside an explicit recording."""

import argparse, io, wave, os, pathlib, requests


def record():
    import sounddevice as sd
    import numpy as np

    print("Listening. Press Enter to finish (30 seconds maximum).", flush=True)
    rate = 48000
    frames = []

    def capture(data, count, timing, status):
        frames.append(data.copy())
        if len(frames) >= 300:
            raise sd.CallbackStop

    with sd.InputStream(
        channels=1, dtype="int16", samplerate=rate, blocksize=4800, callback=capture
    ):
        input()
    if len(frames) < 3:
        raise ValueError("Recording too short")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", "NONE"))
        w.writeframes(np.concatenate(frames).tobytes())
    return buf.getvalue()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--listener")
    p.add_argument("--quiet", action="store_true")
    p.add_argument("--no-autoplay", action="store_true")
    a = p.parse_args()
    root = "http://127.0.0.1:" + os.getenv("DJK_PORT", "8778")
    token = (
        os.getenv("DJK_API_TOKEN")
        or (pathlib.Path(os.environ["LOCALAPPDATA"]) / "DJKefka/dj-api/token")
        .read_text()
        .strip()
    )
    s = requests.Session()
    s.headers["Authorization"] = "Bearer " + token

    def call(path, **kw):
        r = s.post(root + "/v1/" + path, timeout=720, **kw)
        r.raise_for_status()
        return r.json()

    from console_client import RadioClient

    client = RadioClient(s, root, a)
    try:
        call("radio/warm")
    except requests.RequestException as e:
        print("Start the API first.", e)
        return
    print(
        "Type a message or press Enter to record. /stop stops music. /play 1 plays a pick. /open 1 opens YouTube. /quit exits."
    )
    try:
        while True:
            text = input("You > ").strip()
            if text == "/quit":
                break
            if client.command(text):
                continue
            try:
                if not text:
                    text = call(
                        "transcribe",
                        data=record(),
                        headers={"Content-Type": "audio/wav"},
                    )["request"]
                    print("Heard:", text)
                    correction = input(
                        "Enter to send, type a correction, or /retry to discard > "
                    ).strip()
                    if correction == "/retry":
                        continue
                    text = correction or text
                client.submit(text)
            except (requests.RequestException, ValueError) as e:
                print(e)
    finally:
        client.close()


if __name__ == "__main__":
    main()
