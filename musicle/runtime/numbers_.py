"""A chart from a file of numbers. Which column names the rows and which hold numbers is read from the file itself, and nothing is made up."""
import csv
import io
import re
from rpc import Problem

MOST, ROWS = 6, 60


def number(text):
    """12, 1,234.5, 1.234,5, 7 %, $3 or nothing."""
    t = re.sub(r"[\s\u00a0%$€£₽]", "", str(text))
    if not re.fullmatch(r"[-+]?[\d.,]*\d[\d.,]*(e[-+]?\d+)?", t, re.I):
        return None
    if "," in t and "." in t:       # the last one of them is the point
        t = t.replace(",", "") if t.rfind(".") > t.rfind(",") else t.replace(".", "").replace(",", ".")
    elif "," in t:
        t = t.replace(",", "") if re.fullmatch(r"[-+]?\d{1,3}(,\d{3})+", t) else t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return None


def table(path):
    raw = path.read_bytes()[:8_000_000]
    for code in ("utf-8-sig", "utf-16", "cp1251"):
        try:
            text = raw.decode(code)
            if "\0" not in text:
                break
        except UnicodeDecodeError:
            continue
    try:
        kind = csv.Sniffer().sniff(text[:8000], delimiters=",;\t|")
    except csv.Error:
        kind = csv.excel
    return [r for r in csv.reader(io.StringIO(text), kind) if any(c.strip() for c in r)]


def chart(path):
    rows = table(path)
    if len(rows) < 3:
        raise Problem("There are too few rows in it for a chart.")
    wide = max(len(r) for r in rows)
    rows = [r + [""] * (wide - len(r)) for r in rows]
    head = not any(number(c) is not None for c in rows[0]) or sum(number(c) is None for c in rows[0]) > sum(number(c) is None for c in rows[1])
    names, body = (rows[0], rows[1:]) if head else ([f"Column {i + 1}" for i in range(wide)], rows)
    values = [[number(r[c]) for r in body] for c in range(wide)]
    full = [c for c in range(wide) if sum(v is not None for v in values[c]) >= .8 * len(body)]
    words = [c for c in range(wide) if c not in full]
    # Without a column of words the first one names the rows when it only ever grows, such as years.
    label = words[0] if words else full[0] if len(full) > 1 and all(a < b for a, b in zip([v for v in values[full[0]] if v is not None], [v for v in values[full[0]] if v is not None][1:])) else None
    shown = [c for c in full if c != label][:MOST]
    if not shown:
        raise Problem("I found no column of numbers in it.")
    labels = [body[i][label].strip()[:24] if label is not None else str(i + 1) for i in range(len(body))]
    step = -(-len(body) // ROWS)
    take = range(0, len(body), step)

    def middle(c, i):
        part = [v for v in values[c][i:i + step] if v is not None]
        return round(sum(part) / len(part), 6) if part else 0
    ordered = step > 1 or bool(re.match(r"\d{4}|\d{1,2}[./]\d", labels[0]))
    left = len([c for c in full if c != label]) - len(shown)
    note = "; ".join(t for t in (f"{len(body)} rows, each point is the average of {step}" if step > 1 else "", f"{left} more columns are not shown" if left else "") if t)
    return dict(type="chart", title=path.stem[:70], kind="line" if ordered or len(body) > 14 else "bar", labels=[labels[i] for i in take], series=[dict(name=(names[c].strip() or f"Column {c + 1}")[:30], values=[middle(c, i) for i in take]) for c in shown], unit="", note=note)
