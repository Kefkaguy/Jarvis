"""Turns 3D models into clouds of points for the first questions, once, on the developer's PC.

Every shape has the same number of points, so that one can turn into the next. A point is seven bytes: x, y, z, how bright the material is there and
which way the surface looks. Every shape stands with its most telling side to the front.
Run with the app's Python: python tools/make_shapes.py
"""
from pathlib import Path
import json
import os
import re
import struct
import sys
import zipfile
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "musicle/runtime"
sys.path.insert(0, str(RUNTIME))
os.environ["DJK_HOME"] = os.environ.get("SHAPES_CACHE", str(Path(os.environ["TEMP"]) / "jarvis-shapes"))
from PySide6.QtGui import QImage  # noqa: E402
import models3d  # noqa: E402

COUNT = 12000
rng = np.random.default_rng(7)
TYPES = {5120: np.int8, 5121: np.uint8, 5122: np.int16, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
SIZES = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4, "MAT4": 16}


def accessor(g, blob, n):
    a = g["accessors"][n]
    v = g["bufferViews"][a["bufferView"]]
    kind, size = np.dtype(TYPES[a["componentType"]]), SIZES[a["type"]]
    at, step = v.get("byteOffset", 0) + a.get("byteOffset", 0), v.get("byteStride") or kind.itemsize * size
    raw = np.frombuffer(blob, np.uint8, offset=at, count=step * (a["count"] - 1) + kind.itemsize * size)
    out = np.lib.stride_tricks.as_strided(raw, (a["count"], kind.itemsize * size), (step, 1)).copy().view(kind).reshape(a["count"], size)
    return out / np.iinfo(kind).max if a.get("normalized") else out


def matrix(node):
    if "matrix" in node:
        return np.array(node["matrix"], float).reshape(4, 4).T
    x, y, z, w = node.get("rotation", [0, 0, 0, 1])
    turn = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
    m = np.eye(4)
    m[:3, :3] = turn * np.array(node.get("scale", [1, 1, 1]))
    m[:3, 3] = node.get("translation", [0, 0, 0])
    return m


def picture(g, blob, n):
    v = g["bufferViews"][g["images"][n]["bufferView"]]
    q = QImage.fromData(blob[v.get("byteOffset", 0):v.get("byteOffset", 0) + v["byteLength"]]).convertToFormat(QImage.Format_RGBA8888)
    return None if q.isNull() else np.frombuffer(bytes(q.constBits()), np.uint8).reshape(q.height(), q.bytesPerLine())[:, :q.width() * 4].reshape(q.height(), q.width(), 4) / 255


def triangles(data):
    """(corners, brightness at the corners' texture, normals) of everything in the file."""
    size = struct.unpack("<I", data[12:16])[0]
    g, blob = json.loads(data[20:20 + size]), data[20 + size + 8:]
    images, found = {}, []

    def visit(n, above):
        node = g["nodes"][n]
        m = above @ matrix(node)
        if "mesh" in node:
            for p in g["meshes"][node["mesh"]]["primitives"]:
                if p.get("mode", 4) != 4:
                    continue
                at = accessor(g, blob, p["attributes"]["POSITION"]).astype(float) @ m[:3, :3].T + m[:3, 3]
                order = accessor(g, blob, p["indices"]).ravel().astype(int) if "indices" in p else np.arange(len(at))
                order = order[:len(order) // 3 * 3].reshape(-1, 3)
                look = g.get("materials", [{}])[p["material"]].get("pbrMetallicRoughness", {}) if "material" in p else {}
                colour = np.array(look.get("baseColorFactor", [1, 1, 1, 1]))[:3]
                texture = look.get("baseColorTexture")
                uv = accessor(g, blob, p["attributes"]["TEXCOORD_0"])[order].astype(float) if texture and "TEXCOORD_0" in p["attributes"] else None
                source = g["textures"][texture["index"]].get("source") if texture else None
                if source is not None and source not in images:
                    images[source] = picture(g, blob, source)
                found.append((at[order], colour, uv, images.get(source)))
        for c in node.get("children", []):
            visit(c, m)
    for n in g["scenes"][g.get("scene", 0)]["nodes"]:
        visit(n, np.eye(4))
    return found


def scatter(parts):
    """Points spread evenly over the surface, with the brightness of the material and some light from above."""
    corners = np.concatenate([p[0] for p in parts])
    owner = np.concatenate([np.full(len(p[0]), k) for k, p in enumerate(parts)])
    inside = np.concatenate([np.arange(len(p[0])) for p in parts])
    cross = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    area = np.linalg.norm(cross, axis=1)
    pick = rng.choice(len(corners), COUNT * 4, p=area / area.sum())
    a, b = rng.random(COUNT * 4), rng.random(COUNT * 4)
    over = a + b > 1
    a[over], b[over] = 1 - a[over], 1 - b[over]
    weights = np.stack([1 - a - b, a, b], 1)
    points = (corners[pick] * weights[:, :, None]).sum(1)
    normal = cross[pick] / np.maximum(area[pick, None], 1e-12)
    bright = np.ones(len(pick))
    for k, (_, colour, uv, image) in enumerate(parts):
        mine = np.where(owner[pick] == k)[0]
        rgb = np.tile(colour, (len(mine), 1))
        if uv is not None and image is not None and len(mine):
            at = (uv[inside[pick[mine]]] * weights[mine][:, :, None]).sum(1) % 1
            h, w = image.shape[:2]
            rgb = rgb * image[np.minimum(h - 1, (at[:, 1] * h).astype(int)), np.minimum(w - 1, (at[:, 0] * w).astype(int)), :3]
        bright[mine] = rgb @ [.3, .55, .15]
    return thin(points, .16 + .84 * bright ** .75, normal)


def thin(points, bright, normal):
    """From four times too many, the ones that are spaced best: a coarse grid keeps clumps apart."""
    size = np.ptp(points, axis=0).max()
    cell = np.floor((points - points.min(0)) / (size / 84)).astype(int)
    key = cell @ [1, 128, 16384]
    order = rng.permutation(len(points))
    turn = np.zeros(len(points), int)
    seen = {}
    for i in order:
        turn[i] = seen[key[i]] = seen.get(key[i], -1) + 1
    keep = np.lexsort((rng.random(len(points)), turn))[:COUNT]
    return points[keep], bright[keep], normal[keep]


def ball(n):
    v = rng.normal(size=(n, 3))
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def made(kind):
    """The things the viewer builds itself, as formulas."""
    n = COUNT
    t = rng.random(n) * 2 * np.pi
    if kind in ("earth", "moon", "sun", "mars"):
        p = ball(n * 3)
        waves = sum(np.sin(p @ d * f + s) for d, f, s in (([1, .3, .2], 3.1, .4), ([.2, 1, .5], 4.3, 1.7), ([-.6, .2, 1], 5.2, 2.2), ([.7, -.8, .3], 7.9, .9)))
        land = waves > .55
        keep = np.where(land | (rng.random(len(p)) < .5))[0][:n]
        return p[keep], np.where(land[keep], 1., .3)
    if kind == "saturn":
        k = int(n * .5)
        body = ball(k)
        r, a = 1.35 + .95 * rng.random(n - k), t[:n - k]
        r = r[(np.abs(r - 1.98) > .05)]
        a = a[:len(r)]
        ring = np.stack([np.cos(a) * r, np.zeros(len(r)), np.sin(a) * r], 1)
        p = np.concatenate([body, ring])
        tilt = np.array([[np.cos(.42), -np.sin(.42), 0], [np.sin(.42), np.cos(.42), 0], [0, 0, 1]])
        return p @ tilt.T, np.concatenate([.5 + .35 * np.abs(np.sin(body[:, 1] * 9)), .45 + .5 * np.abs(np.sin(r * 14))])
    if kind == "star":
        a = rng.random(n * 4) * 2 * np.pi
        edge = np.array([1.1 if i % 2 == 0 else .46 for i in range(11)])
        at = a / (2 * np.pi) * 10
        lo = at.astype(int)
        r = 1 / ((1 - (at - lo)) / edge[lo] + (at - lo) / edge[lo + 1])
        s = np.sqrt(rng.random(n * 4))
        z = (1 - s) * .34 * np.where(rng.random(n * 4) < .5, 1, -1)
        return np.stack([np.cos(a + np.pi / 2) * r * s, np.sin(a + np.pi / 2) * r * s, z], 1)[:n], (.5 + .5 * np.abs(np.cos(a * 5)))[:n]
    if kind == "heart":
        a, v = rng.random(n) * 2 * np.pi, np.arccos(1 - 2 * rng.random(n))
        x = np.sin(v) * 16 * np.sin(a) ** 3
        y = np.sin(v) * (13 * np.cos(a) - 5 * np.cos(2 * a) - 2 * np.cos(3 * a) - np.cos(4 * a))
        return np.stack([x, y, 6 * np.cos(v)], 1) / 16, .55 + .45 * np.sin(v)
    if kind == "dna":
        k = n // 5 * 2
        u = rng.random(k)
        rail = lambda s: np.stack([np.cos(u * 15 + s) * .55, u * 3.2 - 1.6, np.sin(u * 15 + s) * .55], 1) + rng.normal(size=(k, 3)) * .035
        steps = (rng.integers(0, 24, n - 2 * k) + .5) / 24
        f = rng.random(n - 2 * k)[:, None]
        one = np.stack([np.cos(steps * 15) * .55, steps * 3.2 - 1.6, np.sin(steps * 15) * .55], 1)
        two = np.stack([np.cos(steps * 15 + 2.4) * .55, steps * 3.2 - 1.6, np.sin(steps * 15 + 2.4) * .55], 1)
        return np.concatenate([rail(0), rail(2.4), one * f + two * (1 - f)]), np.concatenate([np.full(k, 1.), np.full(k, .8), np.full(n - 2 * k, .45)])
    if kind == "atom":
        k = n // 4
        core = ball(k) * .2 * rng.random((k, 1)) ** .4
        parts, light = [core], [np.full(k, 1.)]
        for i in range(3):
            a = rng.random(k) * 2 * np.pi
            ring = np.stack([np.cos(a), np.sin(a), np.zeros(k)], 1) * 1.15 + rng.normal(size=(k, 3)) * .012
            spot = rng.random(k) < .16
            ring[spot] = np.array([np.cos(i * 2.), np.sin(i * 2.), 0]) * 1.15 + ball(spot.sum()) * .085
            c, s = np.cos(i * np.pi / 3), np.sin(i * np.pi / 3)
            tip = np.array([[1, 0, 0], [0, .38, -.92], [0, .92, .38]])
            parts.append(ring @ tip.T @ np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]).T)
            light.append(np.where(spot, 1., .6))
        return np.concatenate(parts), np.concatenate(light)
    if kind == "clock":      # ten past ten, as in every shop window
        k = n // 3
        a = rng.random(k) * 2 * np.pi
        rim = np.stack([np.cos(a), np.sin(a), rng.random(k) * .2 - .1], 1) * [1, 1, 1] + rng.normal(size=(k, 3)) * .018
        ticks = []
        for i in range(12):
            m, length = (70 if i % 3 == 0 else 34) * n // 6000, .2 if i % 3 == 0 else .11
            r, w = .9 - rng.random(m) * length, (rng.random(m) - .5) * (.05 if i % 3 == 0 else .03)
            b = i * np.pi / 6
            ticks.append(np.stack([np.sin(b) * r + np.cos(b) * w, np.cos(b) * r - np.sin(b) * w, np.full(m, .06)], 1))
        hands = []
        for b, length, wide, m in ((np.radians(305), .5, .07, 420), (np.radians(60), .74, .05, 480), (np.radians(200), .8, .015, 160)):
            m = m * n // 6000
            r, w = rng.random(m) * length, (rng.random(m) - .5) * wide
            hands.append(np.stack([np.sin(b) * r + np.cos(b) * w, np.cos(b) * r - np.sin(b) * w, np.full(m, .1)], 1))
        mark = np.concatenate([*ticks, *hands])
        rest = max(0, n - k - len(mark))
        a, r = rng.random(rest) * 2 * np.pi, np.sqrt(rng.random(rest)) * .95
        face = np.stack([np.cos(a) * r, np.sin(a) * r, np.full(rest, -.04)], 1)
        return np.concatenate([rim, mark, face]), np.concatenate([np.full(k, .8), np.full(len(mark), 1.), np.full(rest, .1)])
    if kind == "screen":
        k = n // 2
        side, u = rng.integers(0, 4, k), rng.random(k) * 2 - 1
        edge = np.where((side < 2)[:, None], np.stack([u, np.where(side == 0, .58, -.58)], 1), np.stack([np.where(side == 2, 1., -1.), u * .58], 1)) + rng.normal(size=(k, 2)) * .016
        frame = np.concatenate([edge, rng.random((k, 1)) * .12 - .06], 1)
        m = n // 6
        a, b = rng.random(m), rng.random(m)
        a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
        play = np.stack([-.17 + a * .44, .26 - a * .26 - b * .52, np.full(m, .03)], 1)
        foot = np.stack([(rng.random(m // 2) * 2 - 1) * .42, np.full(m // 2, -.8), rng.random(m // 2) * .36 - .18], 1)
        neck = np.stack([(rng.random(m // 4) * 2 - 1) * .07, -.58 - rng.random(m // 4) * .22, np.zeros(m // 4)], 1)
        rest = n - k - m - m // 2 - m // 4
        glass = np.stack([rng.random(rest) * 1.96 - .98, rng.random(rest) * 1.12 - .56, np.full(rest, -.02)], 1)
        return np.concatenate([frame, play, foot, neck, glass]), np.concatenate([np.full(k, .8), np.full(m, 1.), np.full(m // 2 + m // 4, .6), np.full(rest, .1)])
    if kind == "wave":
        x, z = rng.random(n) * 3.2 - 1.6, rng.random(n) * 2.2 - 1.1
        y = .24 * np.sin(x * 3.2) * np.cos(z * 1.6)
        return np.stack([x, y, z], 1), .55 + y * 1.8
    if kind == "solar_system":
        parts, light = [ball(n // 6) * .34], [np.full(n // 6, 1.)]
        for i, (size, d) in enumerate([(.05, .62), (.085, .82), (.09, 1.04), (.07, 1.26), (.2, 1.66), (.16, 2.15), (.12, 2.6), (.12, 2.95)]):
            k = int(260 + 2600 * size)
            a = rng.random(int(170 * d)) * 2 * np.pi
            parts += [ball(k) * size + np.array([np.cos(i * 2.3), 0, np.sin(i * 2.3)]) * d, np.stack([np.cos(a), np.zeros(len(a)), np.sin(a)], 1) * d]
            light += [np.full(k, .95), np.full(len(a), .4)]
        return np.concatenate(parts), np.concatenate(light)
    raise SystemExit("no formula for " + kind)


def best_side(points, bright, normal):
    """Turns it upright so that it shows its broad side, and of the two broad sides the one with more to see on it."""
    best = (-1, 0)
    for n in range(72):
        a = n * np.pi / 36
        x = points[:, 0] * np.cos(a) + points[:, 2] * np.sin(a)
        z = -points[:, 0] * np.sin(a) + points[:, 2] * np.cos(a)
        nz = -normal[:, 0] * np.sin(a) + normal[:, 2] * np.cos(a)
        front = nz > .3 if normal.any() else z > 0
        if front.sum() < 60:
            continue
        cells = np.unique(np.floor(np.stack([x, points[:, 1]], 1)[front] * 24).astype(int), axis=0)
        value = len(cells) ** .8 * (1 + 2.5 * bright[front].std() + 1.4 * bright[front].mean())
        best = max(best, (value, a))
    a = best[1] - .42       # a little from the side shows that it has depth
    turn = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    return points @ turn.T, normal @ turn.T


DRAWN = {"wall-clock": "clock", "television": "screen"}     # their models say too little as points


def main():
    page = (ROOT / "ui/src/meet.tsx").read_text(encoding="utf8")
    known = models3d.catalogue()
    ids = [i for i in dict.fromkeys(re.findall(r"'([a-z0-9]+(?:-[a-z0-9]+)*)'", page)) if i in known]
    names, rows = [], []
    for key in ids:
        m = dict(made=DRAWN[key]) if key in DRAWN else known[key]
        points, bright, *normal = made(m["made"]) if "made" in m else scatter(triangles(models3d.packed(m["url"], m.get("include"))))
        pick = rng.permutation(len(points))[:COUNT] if len(points) >= COUNT else rng.integers(0, len(points), COUNT)
        normal = normal[0] if normal else np.zeros_like(points) if m["made"] not in ("earth", "saturn", "heart", "moon", "sun", "mars") else points / np.maximum(np.linalg.norm(points, axis=1, keepdims=True), 1e-9)
        if m.get("made") == "saturn":
            normal[len(normal) // 2:] = 0
        points, bright, normal = points[pick], np.clip(bright[pick], 0, 1), normal[pick]
        low, high = np.percentile(bright, [4, 94])       # dark things are lifted until their own contrast can be seen
        bright = np.clip(.34 + .66 * (bright - low) / max(high - low, .22), 0, 1)
        if "made" not in m:
            points, normal = best_side(points / np.abs(points).max(), bright, normal)
        points = points - (points.max(0) + points.min(0)) / 2
        points /= np.sqrt((points ** 2).sum(1).max())
        # In one order for all shapes, from below upwards and around, so that neighbours stay neighbours while they travel.
        order = np.lexsort((np.arctan2(points[:, 2], points[:, 0]), np.round(points[:, 1] * 9)))
        points, bright, normal = points[order], bright[order], normal[order]
        rows.append(np.concatenate([np.round(points * 127).astype(np.int8).view(np.uint8), np.round(bright[:, None] * 255).astype(np.uint8), np.round(normal * 127).astype(np.int8).view(np.uint8)], 1).T.tobytes())
        names.append(key)
        print(f"{key:18} {np.ptp(points, axis=0).round(2)}  light {bright.mean():.2f}", flush=True)
    with zipfile.ZipFile(RUNTIME / "shapes.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name, row in zip(names, rows):
            out.writestr(name, row)
    print(len(names), "shapes,", (RUNTIME / "shapes.zip").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
