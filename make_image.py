"""Draw docs/result.png from the real output CSV, for the README and portfolio."""
import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent


def font(size, bold=False):
    return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", size)


with (HERE / "output" / "invoices.csv").open(encoding="utf-8-sig") as handle:
    rows = list(csv.DictReader(handle))

image = Image.new("RGB", (1600, 900), "#f5f7fa")
draw = ImageDraw.Draw(image)
draw.text((70, 60), "PDF invoices to CSV, with total checks", font=font(56, True), fill="#17202a")
draw.text((70, 140), "Python demo on fictional sample invoices", font=font(30), fill="#5d6d7e")

columns = (("File", 70), ("Invoice", 420), ("Total", 600), ("Status", 760), ("Why", 950))
y = 230
draw.rectangle((50, y, 1550, y + 70), fill="#17202a")
for title, x in columns:
    draw.text((x, y + 18), title, font=font(30, True), fill="white")
for row in rows:
    y += 100
    draw.rectangle((50, y - 15, 1550, y + 70), fill="white", outline="#d5dbdb")
    ok = row["status"] == "OK"
    values = (row["file"], row["invoice_no"] or "-", row["total"] or "-", row["status"], row["problems"] or "-")
    for (title, x), value in zip(columns, values):
        colour = ("#1e8449" if ok else "#c0392b") if title == "Status" else "#17202a"
        draw.text((x, y + 10), value, font=font(28, title == "Status"), fill=colour)
draw.text((70, 800), "Text-based PDFs. Scanned pages are flagged, not read.", font=font(28), fill="#5d6d7e")
(HERE / "docs").mkdir(exist_ok=True)
image.save(HERE / "docs" / "result.png")
