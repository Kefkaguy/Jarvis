"""Sound as numbers for the intelligence core, and answers cut where a speaker would breathe."""
import re
import numpy as np

EDGES = np.geomspace(90, 6500, 13)


def bands(samples, rate):
    """Twelve loudness values from 0 to 1, low to high, of a short piece of sound."""
    x = np.asarray(samples, "f")
    if len(x) < 64:
        return [0.] * 12
    power = np.abs(np.fft.rfft(x * np.hanning(len(x)))) / len(x)
    at = np.fft.rfftfreq(len(x), 1 / rate)
    out = []
    for low, high in zip(EDGES, EDGES[1:]):
        inside = power[(at >= low) & (at < high)]
        value = float(inside.max()) if len(inside) else float(np.interp((low + high) / 2, at, power))
        # Speech falls off towards the top, so the high bands count for more.
        out.append(round(min(1., (value / 900) ** .55 * (low / 400) ** .22), 2))
    return out


def sentences(text, enough=70):
    """Pieces that are spoken one after another. Short answers stay whole, so nothing changes for them."""
    text = text.strip()
    if len(text) < enough + 30:
        return [text] if text else []
    out = []
    for piece in re.split(r"(?<=[.!?…])[»”\")]*\s+(?=[«“\"(]?[A-ZА-ЯЁ0-9])", text):
        # "Mr. Smith" and tiny remarks belong to what surrounds them.
        if out and (len(out[-1]) < (28 if len(out) == 1 else enough) or re.search(r"\b(Mr|Mrs|Dr|St|No|г|ул|т\.д|т\.п)\.$", out[-1])):
            out[-1] += " " + piece
        else:
            out.append(piece)
    # One very long sentence is cut at a comma rather than arriving late.
    return [part for piece in out for part in ([piece] if len(piece) <= 420 else re.findall(r".{1,400}(?:[,;:]\s|$)|.{1,400}", piece))]


def closer(samples, rate, pause=.24):
    """Between two sentences of one answer the silence of both ends adds up. This leaves one breath."""
    x = np.asarray(samples)
    loud = np.flatnonzero(np.abs(x.astype("i4")) > 260)
    return x[:min(len(x), loud[-1] + int(rate * pause))] if len(loud) else x


def short(text, most=330):
    """The beginning of a written answer, for saying it aloud. Nobody wants a page read to them unasked."""
    text = readable(re.sub(r"\s*\[\d{1,2}\]", "", text))
    out = ""
    for piece in sentences(text):
        if out and len(out) + len(piece) > most:
            break
        out += (" " if out else "") + piece
    return out


def readable(text):
    """Written Markdown as something that can be said."""
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    text = re.sub(r"^\s*\|.*\|\s*$", "", text, flags=re.M)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"^\s*(#{1,6}|[-*+•]|>)\s+", "", text, flags=re.M)
    text = re.sub(r"[*_`~]", "", text)
    text = re.sub(r"([^\s.!?:;,])\s*\n+", r"\1. ", text)
    return " ".join(text.split())
