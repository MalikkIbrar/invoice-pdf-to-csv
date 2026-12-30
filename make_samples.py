"""Make fictional sample invoices (no real company or customer)."""
from pathlib import Path

from reportlab.pdfgen import canvas

ITEMS = [("Blue widget", 4, "12.50", "50.00"), ("Steel bracket", 10, "3.20", "32.00")]


def invoice(path, number, items=ITEMS, subtotal="82.00", tax="8.20", total="90.20"):
    pdf = canvas.Canvas(str(path))
    pdf.drawString(50, 800, "Sample Supplies (fictional)")
    pdf.drawString(50, 780, f"Invoice No: {number}")
    pdf.drawString(50, 765, "Date: 2026-12-01")
    y = 735
    pdf.drawString(50, y, "Description")
    for x, title in ((330, "Qty"), (420, "Price"), (500, "Amount")):
        pdf.drawRightString(x, y, title)
    for description, qty, price, amount in items:
        y -= 18
        pdf.drawString(50, y, description)
        pdf.drawRightString(330, y, str(qty))
        pdf.drawRightString(420, y, price)
        pdf.drawRightString(500, y, amount)
    for label, value in (("Subtotal", subtotal), ("Tax 10%", tax), ("Total", total)):
        y -= 18
        pdf.drawString(360, y, label)
        pdf.drawRightString(500, y, value)
    pdf.save()


def make(folder):
    folder.mkdir(parents=True, exist_ok=True)
    invoice(folder / "a_good.pdf", "INV-001")
    invoice(folder / "b_wrong_total.pdf", "INV-002", total="99.20")
    blank = canvas.Canvas(str(folder / "c_scanned.pdf"))  # shapes only, like a scan
    blank.rect(50, 500, 400, 300)
    blank.save()
    (folder / "d_broken.pdf").write_bytes(b"not a pdf")


if __name__ == "__main__":
    make(Path(__file__).parent / "samples")
