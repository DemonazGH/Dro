"""Put the page together from ``src/`` and ``tables/`` as one file that opens without a server.

    python prototypes/interactive/build.py
"""
from pathlib import Path

here = Path(__file__).parent
tables = {mark: (here / "tables" / name).read_text() for mark, name in (
    ("__RUNS__", "runs.json"), ("__GLYPHS__", "glyphs.json"), ("__SPACING__", "spacing.json"),
    ("__TRUNC__", "trunc.json"), ("__LENS__", "lens.json"), ("__INK__", "ink.json"),
)}
script = (here / "src" / "app.js").read_text()
for mark, table in tables.items():
    assert script.count(mark) == 1, mark
    script = script.replace(mark, table)
body = (here / "src" / "page.html").read_text().replace("__CSS__", (here / "src" / "styles.css").read_text()).replace("__JS__", script)
page = (
    '<!doctype html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
    '<meta name="viewport" content="width=device-width, initial-scale=1">\n</head>\n<body style="margin:0">\n'
    f"{body}\n</body>\n</html>\n"
)
(here / "index.html").write_text(page)
print("index.html", len(page.encode()), "bytes")
