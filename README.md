# Invoice PDF to CSV, with arithmetic checks

Demo on fictional invoices. Not client work.

![Result table: which invoices passed and why others need review](docs/result.png)

Reads every PDF in a folder and writes `invoices.csv` and `line_items.csv`. An invoice is marked `REVIEW`, with the reason, when:

- a field is missing (number, date, subtotal, tax, total)
- quantity x price differs from the line amount
- the lines do not add up to the subtotal, or subtotal + tax (minus a `Discount` line and plus a `Shipping`, `Freight` or `Delivery` charge line, if present) differs from the total
- the PDF has no text layer (scanned) or cannot be opened
- two files carry the same invoice number (possible double payment; suppliers are not told apart)

```
pip install -r requirements.txt
python make_samples.py
python extract.py samples --out output
python -m pytest
```

## Limits

- Text-based PDFs only. No OCR: scanned invoices are flagged, not read.
- Tested only on the single layout made by `make_samples.py`. Another supplier's layout needs its own patterns.
- Dates are read as `YYYY-MM-DD` or with an English month name (`1 December 2026`, `Dec 1, 2026`) and written as `YYYY-MM-DD`. Number-only forms such as `01/02/2026` are not read, because day and month can be confused.
- Quantities may have up to three decimals (`1.5` hours); the line amount is compared after rounding to cents.
- Amounts need two decimals with `.` as the decimal mark. Amounts written another way (such as `1.234,50`) are not read: the invoice is marked `REVIEW`.
- `$`, `£`, `€` and the codes `USD`, `GBP`, `EUR` next to an amount are read and listed in a `currency` column; a file that mixes two currencies is marked `REVIEW`. No conversion, and other currencies (such as `PKR`) are not read.
