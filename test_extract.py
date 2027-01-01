import csv

from extract import check, parse, run, safe
from make_samples import invoice, make


def test_batch_flags_the_right_files(tmp_path):
    make(tmp_path / "in")
    invoices, items = run(tmp_path / "in", tmp_path / "out")
    status = {row["file"]: (row["status"], row["problems"]) for row in invoices}
    assert status["a_good.pdf"] == ("OK", "")
    assert status["b_wrong_total.pdf"] == ("REVIEW", "subtotal + tax differs from total")
    assert "needs OCR" in status["c_scanned.pdf"][1]
    assert "cannot open PDF" in status["d_broken.pdf"][1]
    assert len(items) == 4
    with (tmp_path / "out" / "invoices.csv").open(encoding="utf-8-sig") as handle:
        first = next(csv.DictReader(handle))
    assert (first["invoice_no"], first["total"]) == ("INV-001", "90.20")


def test_thousands_and_bad_line(tmp_path):
    invoice(tmp_path / "x.pdf", "INV-9", items=[("Server rack 42U", 2, "1,500.00", "2,900.00")],
            subtotal="2,900.00", tax="0.00", total="2,900.00")
    invoices, items = run(tmp_path, tmp_path / "out")
    assert items[0]["description"] == "Server rack 42U"
    assert invoices[0]["problems"] == "line 1: qty x price differs from amount"


def test_same_invoice_number_twice_is_flagged(tmp_path):
    for name in ("first.pdf", "copy.pdf"):
        invoice(tmp_path / name, "INV-7", items=[("Cable", 1, "5.00", "5.00")],
                subtotal="5.00", tax="0.00", total="5.00")
    invoices, _ = run(tmp_path, tmp_path / "out")
    assert [(row["file"], row["status"], row["problems"]) for row in invoices] == [
        ("copy.pdf", "REVIEW", "same invoice number as first.pdf"),
        ("first.pdf", "REVIEW", "same invoice number as copy.pdf"),
    ]


def test_missing_fields_are_reported():
    header, lines = parse("Invoice No: 5")
    assert "missing total" in check(header, lines)
    assert "no line items" in check(header, lines)


def test_formula_text_is_neutralised():
    assert safe("=HYPERLINK(1)") == "'=HYPERLINK(1)"
    assert safe("-12.00") == "-12.00"


def test_other_number_formats_are_not_cut_short():
    header, _ = parse("Subtotal: 1.234,50\nTotal: 1.234,50")
    assert header == {}
    assert parse("Total: 90.2050")[0] == {}
    assert parse("Total: 1,234.50")[0] == {"total": "1,234.50"}


def test_currency_signs_are_read(tmp_path):
    invoice(tmp_path / "a.pdf", "INV-1", items=[("Cable", 2, "$5.00", "$10.00")],
            subtotal="$10.00", tax="$0.00", total="$10.00")
    invoice(tmp_path / "b.pdf", "INV-2", items=[("Cable", 1, "£5.00", "£5.00")],
            subtotal="£5.00", tax="£0.00", total="€5.00")
    invoices, items = run(tmp_path, tmp_path / "out")
    assert (invoices[0]["status"], invoices[0]["currency"], invoices[0]["total"]) == ("OK", "$", "10.00")
    assert items[0]["amount"] == "10.00"
    assert invoices[1]["problems"] == "more than one currency"


def test_currency_codes_are_read(tmp_path):
    invoice(tmp_path / "a.pdf", "INV-1", items=[("Cable", 2, "USD 5.00", "10.00 USD")],
            subtotal="USD $10.00", tax="0.00 USD", total="$10.00 USD")
    invoice(tmp_path / "b.pdf", "INV-2", items=[("Cable", 1, "5.00", "5.00")],
            subtotal="5.00 GBP", tax="0.00", total="EUR 5.00")
    invoices, items = run(tmp_path, tmp_path / "out")
    assert (invoices[0]["status"], invoices[0]["currency"], invoices[0]["total"]) == ("OK", "$ USD", "10.00")
    assert (items[0]["unit_price"], items[0]["amount"]) == ("5.00", "10.00")
    assert invoices[1]["problems"] == "more than one currency"


def test_dates_with_month_names():
    for text in ("1 December 2026", "December 1, 2026", "01 Dec 2026", "Dec 1 2026", "2026-12-01"):
        assert parse(f"Date: {text}")[0]["date"] == "2026-12-01", text
    for text in ("31 February 2026", "01/02/2026", "5 Items 2026"):
        assert "date" not in parse(f"Date: {text}")[0], text


def test_discount_is_taken_off_before_the_total_check():
    rows = "Subtotal: 100.00\n{}\nTax: 9.00\nTotal: {}"
    for line in ("Discount: -10.00", "Discount (10%): 10.00", "Discount: -$10.00"):
        header, lines = parse(rows.format(line, "99.00"))
        assert lines == [], line
        assert "subtotal - discount + tax differs from total" not in check(header, lines), line
    header, lines = parse(rows.format("Discount: 10.00", "109.00"))
    assert "subtotal - discount + tax differs from total" in check(header, lines)


def test_shipping_is_added_before_the_total_check():
    rows = "Subtotal: 100.00\n{}\nTax: 9.00\nTotal: {}"
    for line in ("Shipping: 5.00", "Shipping & Handling $5.00", "Delivery fee: 5.00", "Freight 5.00"):
        header, lines = parse(rows.format(line, "114.00"))
        assert header["shipping"] == "5.00" and lines == [], line
        assert not any("total" in p and "differs" in p for p in check(header, lines)), line
    header, lines = parse(rows.format("Shipping: 5.00", "109.00"))
    assert "subtotal + shipping + tax differs from total" in check(header, lines)


def test_decimal_quantities_are_read_and_rounded_to_cents():
    header, lines = parse("Consulting 1.5 80.00 120.00\nCopper wire 0.333 10.00 3.33\nLabour 2.5 10.00 20.00")
    assert [line["qty"] for line in lines] == ["1.5", "0.333", "2.5"]
    assert [p for p in check(header, lines) if p.startswith("line ")] == ["line 3: qty x price differs from amount"]
