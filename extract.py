"""Read text-based PDF invoices into CSV and flag the ones whose numbers do not add up.

Uses pypdf (BSD licence). Scanned invoices (images) are not read: they are flagged.
"""
import argparse
import csv
import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from pypdf import PdfReader

# The lookahead stops "1.234,50" from being read as 1.23: an unknown format is left missing.
MONEY = r"-?[\d,]+\.\d{2}(?![.,]?\d)"
# A currency sign or code next to an amount: "$1,200.00", "USD 5.00", "5.00 EUR".
CURRENCY = re.compile(
    r"(?:(?:[$£€]|\b(?:USD|GBP|EUR)\b) ?){1,2}(?=-?[\d,]+\.\d{2})"
    r"|(?<=\d\.\d{2}) ?(?:USD|GBP|EUR)\b"
)
TOKEN = re.compile(r"[$£€]|USD|GBP|EUR")
# A sign and its code are the same money, so "$5.00 USD" is not a mix.
SAME = {"$": "USD", "£": "GBP", "€": "EUR"}
LINE = re.compile(rf"^(?P<description>.+?)\s+(?P<qty>\d+(?:\.\d{{1,3}})?)\s+(?P<unit_price>{MONEY})\s+(?P<amount>{MONEY})$")
# A month name cannot be mistaken for a day, so these are safe to convert. 01/02/2026 is not.
DATE = r"\d{4}-\d{2}-\d{2}|\d{1,2} [A-Za-z]{3,9},? \d{4}|[A-Za-z]{3,9} \d{1,2},? \d{4}"
DATE_FORMATS = ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y")
FIELDS = {
    "invoice_no": re.compile(r"^Invoice\s*(?:No\.?|Number|#)\s*:?\s*(\S+)", re.I),
    "date": re.compile(rf"^(?:Invoice )?Date\s*:?\s*({DATE})", re.I),
    "subtotal": re.compile(rf"^Sub\s*total\s*:?\s*({MONEY})", re.I),
    "tax": re.compile(rf"^(?:Tax|VAT|GST)\b.*?({MONEY})$", re.I),
    "total": re.compile(rf"^(?:Grand )?Total(?: due)?\s*:?\s*({MONEY})", re.I),
}
# Not every invoice has one, so it is never reported as missing. "-5.00" and "5.00" both mean money off.
DISCOUNT = re.compile(rf"^Discount\s*(?:\([^)]*\))?\s*:?\s*({MONEY})$", re.I)
# Optional too. Only a plain charge line counts: "Shipping 12.00", not a shipping address.
SHIPPING = re.compile(rf"^(?:Shipping|Freight|Delivery)(?: (?:fee|charge|cost)s?| (?:&|and) handling)?\s*:?\s*({MONEY})$", re.I)
INVOICE_COLUMNS = [*FIELDS, "discount", "shipping", "currency", "file", "status", "problems"]
LINE_COLUMNS = ["file", "invoice_no", "description", "qty", "unit_price", "amount"]


def money(text):
    return Decimal(text.replace(",", ""))


def iso_date(text):
    """Return the date as YYYY-MM-DD, or None when it is not a real date."""
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text.replace(",", ""), pattern).date().isoformat()
        except ValueError:
            pass
    return None


def parse(text):
    """Return (header fields, line items) found in the text of one invoice."""
    header, lines = {}, []
    for raw in text.splitlines():
        row = CURRENCY.sub("", " ".join(raw.split()))
        for name, pattern in FIELDS.items():
            match = pattern.match(row)
            if match:
                value = iso_date(match.group(1)) if name == "date" else match.group(1)
                if value is not None:  # an impossible date stays missing
                    header[name] = value
                break
        else:
            if discount := DISCOUNT.match(row):
                header["discount"] = discount.group(1)
            elif shipping := SHIPPING.match(row):
                header["shipping"] = shipping.group(1)
            elif match := LINE.match(row):
                lines.append(match.groupdict())
    return header, lines


def check(header, lines):
    """List every reason a person should look at this invoice."""
    problems = [f"missing {name}" for name in FIELDS if name not in header]
    if not lines:
        problems.append("no line items")
    for number, line in enumerate(lines, 1):
        product = Decimal(line["qty"]) * money(line["unit_price"])  # qty can be 1.5 (hours, kg)
        if product.quantize(Decimal("0.01"), ROUND_HALF_UP) != money(line["amount"]):
            problems.append(f"line {number}: qty x price differs from amount")
    if lines and "subtotal" in header:
        if sum(money(line["amount"]) for line in lines) != money(header["subtotal"]):
            problems.append("lines do not add up to subtotal")
    if {"subtotal", "tax", "total"} <= header.keys():
        off = abs(money(header.get("discount", "0.00")))
        extra = money(header.get("shipping", "0.00"))
        if money(header["subtotal"]) - off + extra + money(header["tax"]) != money(header["total"]):
            formula = "subtotal" + (" - discount" if off else "") + (" + shipping" if extra else "") + " + tax"
            problems.append(f"{formula} differs from total")
    return problems


def read_text(path):
    reader = PdfReader(path)
    return "\n".join(page.extract_text(extraction_mode="layout") or "" for page in reader.pages)


def process(path):
    try:
        text = read_text(path)
    except Exception as error:  # one bad file must not stop the batch
        header, lines, problems = {}, [], [f"cannot open PDF ({type(error).__name__})"]
    else:
        if text.strip():
            header, lines = parse(text)
            problems = check(header, lines)
            signs = sorted({token for match in CURRENCY.findall(text) for token in TOKEN.findall(match)})
            header["currency"] = " ".join(signs)
            if len({SAME.get(sign, sign) for sign in signs}) > 1:
                problems.append("more than one currency")
        else:
            header, lines, problems = {}, [], ["no text layer (scanned?), needs OCR"]
    invoice = {
        **header,
        "file": path.name,
        "status": "REVIEW" if problems else "OK",
        "problems": "; ".join(problems),
    }
    items = [{**line, "file": path.name, "invoice_no": header.get("invoice_no", "")} for line in lines]
    return invoice, items


def flag_duplicates(invoices):
    """Mark files that share an invoice number, so nobody pays the same bill twice."""
    files = {}
    for invoice in invoices:
        if invoice.get("invoice_no"):
            files.setdefault(invoice["invoice_no"], []).append(invoice["file"])
    for invoice in invoices:
        others = [name for name in files.get(invoice.get("invoice_no"), []) if name != invoice["file"]]
        if others:
            note = f"same invoice number as {', '.join(others)}"
            invoice["problems"] = "; ".join(filter(None, [invoice["problems"], note]))
            invoice["status"] = "REVIEW"


def safe(value):
    """Stop spreadsheet apps from running PDF text as a formula."""
    text = str(value)
    if text.startswith(("=", "+", "@", "\t")) or (text.startswith("-") and not re.fullmatch(MONEY, text)):
        return "'" + text
    return text


def write_csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, columns)
        writer.writeheader()
        writer.writerows({key: safe(row.get(key, "")) for key in columns} for row in rows)


def run(folder, output):
    invoices, items = [], []
    for path in sorted(folder.glob("*.pdf")):
        invoice, lines = process(path)
        invoices.append(invoice)
        items.extend(lines)
    flag_duplicates(invoices)
    output.mkdir(parents=True, exist_ok=True)
    write_csv(output / "invoices.csv", INVOICE_COLUMNS, invoices)
    write_csv(output / "line_items.csv", LINE_COLUMNS, items)
    return invoices, items


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--out", type=Path, default=Path("output"))
    args = cli.parse_args()
    invoices, items = run(args.folder, args.out)
    review = sum(invoice["status"] == "REVIEW" for invoice in invoices)
    print(f"{len(invoices)} invoices, {len(items)} lines, {review} to review -> {args.out}")


if __name__ == "__main__":
    main()
