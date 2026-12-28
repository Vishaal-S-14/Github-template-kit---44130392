"""File extraction: read billing invoices and save each one separately to logs.md.

Run with:  streamlit run file_extraction.py

The 5 sample invoices below are AI-generated (synthetic, fictional companies).
They are shown one at a time; each extraction is appended to logs.md as its own
section. Amounts are re-checked with Decimal arithmetic in Python, not guessed.
"""

from __future__ import annotations

import io
import re
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

BASE_DIR = Path(__file__).resolve().parent
LOG_PATH = BASE_DIR / "logs.md"
LOG_HEADER = "# Invoice Extraction Logs\n\nEach invoice is saved as its own section below.\n\n"
AMOUNT = r"([\d,]+(?:\.\d{1,2})?)"
TOLERANCE = Decimal("0.02")

# ---------------------------------------------------------------------------
# AI-generated sample invoice data (one entry per invoice)
# ---------------------------------------------------------------------------
SAMPLE_INVOICES = [
    ("sample_invoice_1", """\
INVOICE
Invoice No: INV-2026-1001
Invoice Date: 2026-11-03
Due Date: 2026-11-18
Vendor: BrightWave Supplies Pvt Ltd
Bill To: Arun Traders
Currency: INR

Description | Qty | Unit Price | Amount
A4 Copier Paper (ream) | 40 | 285.00 | 11,400.00
Ballpoint Pens (box of 50) | 6 | 420.00 | 2,520.00
Desk Organiser | 4 | 650.00 | 2,600.00

Subtotal: 16,520.00
Tax (18%): 2,973.60
Total: 19,493.60

Thank you for your business.
"""),
    ("sample_invoice_2", """\
INVOICE
Invoice No: INV-2026-1002
Invoice Date: 2026-11-09
Due Date: 2026-12-09
Vendor: Nova Cloud Services
Bill To: Kaveri Tech Solutions
Currency: USD

Description | Qty | Unit Price | Amount
Cloud Hosting - Standard Plan | 3 | 250.00 | 750.00
Managed Backup Add-on | 3 | 45.00 | 135.00
Priority Support Hours | 10 | 30.00 | 300.00

Subtotal: 1,185.00
Discount: 120.00
Tax (8.5%): 90.53
Total: 1,155.53

Thank you for your business.
"""),
    ("sample_invoice_3", """\
INVOICE
Invoice No: INV-2026-1003
Invoice Date: 2026-11-14
Due Date: 2026-11-28
Vendor: GreenLeaf Catering Co
Bill To: Meridian Events
Currency: INR

Description | Qty | Unit Price | Amount
Veg Lunch Box | 120 | 180.00 | 21,600.00
Fruit Platter | 15 | 750.00 | 11,250.00
Packaged Water (case) | 10 | 240.00 | 2,400.00

Subtotal: 35,250.00
Tax (5%): 1,762.50
Total: 37,012.50

Thank you for your business.
"""),
    ("sample_invoice_4", """\
INVOICE
Invoice No: INV-2026-1004
Invoice Date: 2026-11-21
Due Date: 2026-12-06
Vendor: Apex Auto Parts Ltd
Bill To: Sundar Motors
Currency: INR

Description | Qty | Unit Price | Amount
Brake Pad Set | 12 | 1,850.00 | 22,200.00
Engine Oil 5W-30 (4L) | 20 | 2,100.00 | 42,000.00
Air Filter | 15 | 480.00 | 7,200.00

Subtotal: 71,400.00
Discount: 500.00
Tax (18%): 12,762.00
Total: 83,662.00

Thank you for your business.
"""),
    ("sample_invoice_5", """\
INVOICE
Invoice No: INV-2026-1005
Invoice Date: 2026-12-02
Due Date: 2026-12-17
Vendor: Skyline Printing House
Bill To: Orchid Publications
Currency: USD

Description | Qty | Unit Price | Amount
Book Printing (500 copies) | 2 | 1,450.00 | 2,900.00
Cover Lamination | 2 | 180.00 | 360.00
Courier Packaging | 5 | 35.00 | 175.00

Subtotal: 3,435.00
Tax (10%): 343.50
Total: 3,778.50

Thank you for your business.
"""),
]


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------
class ExtractionError(ValueError):
    """Raised when a file cannot be read or contains no usable text."""


def read_invoice_text(filename: str, data: bytes) -> str:
    """Return the plain text of an uploaded PDF or TXT invoice."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader

        try:
            reader = PdfReader(io.BytesIO(data))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # corrupt or locked PDF
            raise ExtractionError("Could not open this PDF. Is it corrupt or locked?") from exc
    elif suffix == ".txt":
        text = data.decode("utf-8", errors="replace")
    else:
        raise ExtractionError("Unsupported file type. Upload a PDF or TXT invoice.")
    if not text.strip():
        raise ExtractionError("No readable text found. Scanned images need OCR, which this app does not do.")
    return text


def _money(value: str) -> Decimal:
    return Decimal(value.replace(",", "").strip())


def _find(pattern: str, text: str) -> str | None:
    match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else None


def _find_money(pattern: str, text: str) -> Decimal | None:
    raw = _find(pattern, text)
    if raw is None:
        return None
    try:
        return _money(raw)
    except InvalidOperation:
        return None


def _parse_line_items(text: str) -> list[dict[str, Any]]:
    """Read table rows written as: Description | Qty | Unit Price | Amount."""
    items: list[dict[str, Any]] = []
    for line in text.splitlines():
        parts = [part.strip() for part in line.split("|")]
        if len(parts) != 4:
            continue
        try:
            qty, unit_price, amount = Decimal(parts[1]), _money(parts[2]), _money(parts[3])
        except InvalidOperation:
            continue  # header row or malformed row
        items.append({"description": parts[0], "qty": qty, "unit_price": unit_price, "amount": amount})
    return items


def _check(name: str, passed: bool, detail: str) -> dict[str, Any]:
    return {"name": name, "passed": passed, "detail": detail}


def extract_invoice(text: str) -> dict[str, Any]:
    """Extract fields from invoice text and verify the arithmetic."""
    fields = {
        "invoice_number": _find(r"Invoice\s*(?:No|Number|#)\s*[:.]?\s*([A-Z0-9][A-Z0-9\-/]*)", text),
        "invoice_date": _find(r"Invoice\s*Date\s*:\s*(.+)", text),
        "due_date": _find(r"Due\s*Date\s*:\s*(.+)", text),
        "vendor": _find(r"(?:Vendor|From)\s*:\s*(.+)", text),
        "bill_to": _find(r"(?:Bill\s*To|Customer)\s*:\s*(.+)", text),
        "currency": (_find(r"Currency\s*:\s*([A-Za-z]{3})", text) or "").upper() or None,
    }
    line_items = _parse_line_items(text)
    subtotal = _find_money(r"^\s*Sub\s*-?total\s*:\s*" + AMOUNT, text)
    discount = _find_money(r"^\s*Discount[^:\n]*:\s*-?\s*" + AMOUNT, text) or Decimal("0")
    tax = _find_money(r"^\s*Tax[^:\n]*:\s*" + AMOUNT, text)
    total = _find_money(r"^\s*(?:Grand\s+)?Total(?:\s+Due)?\s*:\s*" + AMOUNT, text)
    rate_raw = _find(r"^\s*Tax\s*\(\s*(\d+(?:\.\d+)?)\s*%\s*\)", text)
    tax_rate = Decimal(rate_raw) if rate_raw else None

    checks: list[dict[str, Any]] = []
    items_sum = sum((item["amount"] for item in line_items), Decimal("0"))
    if line_items and subtotal is not None:
        checks.append(_check("Line items add up to subtotal", abs(items_sum - subtotal) <= TOLERANCE,
                             f"items {items_sum:.2f} vs subtotal {subtotal:.2f}"))
    else:
        checks.append(_check("Line items add up to subtotal", False, "line items or subtotal missing"))

    if subtotal is not None and tax is not None and total is not None:
        expected = subtotal - discount + tax
        checks.append(_check("Subtotal - discount + tax equals total", abs(expected - total) <= TOLERANCE,
                             f"computed {expected:.2f} vs total {total:.2f}"))
    else:
        checks.append(_check("Subtotal - discount + tax equals total", False, "subtotal, tax or total missing"))

    if subtotal is not None and tax is not None and tax_rate is not None:
        expected_tax = (subtotal - discount) * tax_rate / Decimal(100)
        checks.append(_check(f"Tax matches {tax_rate}% rate", abs(expected_tax - tax) <= TOLERANCE,
                             f"computed {expected_tax:.2f} vs tax {tax:.2f}"))

    missing = [n for n in ("invoice_number", "invoice_date", "vendor", "bill_to") if not fields[n]]
    if total is None:
        missing.append("total")
    if not line_items:
        missing.append("line_items")

    passed = all(c["passed"] for c in checks) and not missing
    return {
        "fields": fields,
        "line_items": line_items,
        "amounts": {"subtotal": subtotal, "discount": discount, "tax_rate": tax_rate, "tax": tax, "total": total},
        "checks": checks,
        "missing": missing,
        "status": "OK" if passed else "REVIEW",
    }


def money_text(value: Decimal | None, currency: str | None = None) -> str:
    """Format an amount as '1,234.50 INR' (or '-' when missing)."""
    if value is None:
        return "-"
    text = f"{value:,.2f}"
    return f"{text} {currency}" if currency else text


def qty_text(value: Decimal) -> str:
    """Show whole quantities without decimals."""
    return str(int(value)) if value == value.to_integral_value() else str(value)


# ---------------------------------------------------------------------------
# logs.md
# ---------------------------------------------------------------------------
def reset_log() -> None:
    """Start a fresh logs.md."""
    LOG_PATH.write_text(LOG_HEADER, encoding="utf-8")


def append_invoice_log(label: str, source_name: str, result: dict[str, Any]) -> bool:
    """Write one invoice as its own section; return False if already logged."""
    if not LOG_PATH.exists() or not LOG_PATH.read_text(encoding="utf-8").strip():
        reset_log()
    marker = f"<!-- source: {source_name} -->"
    if marker in LOG_PATH.read_text(encoding="utf-8"):
        return False

    f, a = result["fields"], result["amounts"]
    cur = f["currency"]
    status = "All checks passed" if result["status"] == "OK" else "Needs review"
    rate = f" ({a['tax_rate']}%)" if a["tax_rate"] is not None else ""
    lines = [
        f"## {label}: {f['invoice_number'] or 'unknown number'}",
        marker,
        "",
        f"- **Source:** `{source_name}`",
        f"- **Processed at:** {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"- **Vendor:** {f['vendor'] or '-'}",
        f"- **Bill to:** {f['bill_to'] or '-'}",
        f"- **Invoice date:** {f['invoice_date'] or '-'}",
        f"- **Due date:** {f['due_date'] or '-'}",
        f"- **Currency:** {cur or '-'}",
        f"- **Status:** {status}",
        "",
        "| Description | Qty | Unit price | Amount |",
        "|---|---|---|---|",
    ]
    for item in result["line_items"]:
        lines.append(f"| {item['description']} | {qty_text(item['qty'])} | "
                     f"{money_text(item['unit_price'])} | {money_text(item['amount'])} |")
    lines += [
        "",
        f"- **Subtotal:** {money_text(a['subtotal'], cur)}",
        f"- **Discount:** {money_text(a['discount'], cur)}",
        f"- **Tax{rate}:** {money_text(a['tax'], cur)}",
        f"- **Total:** {money_text(a['total'], cur)}",
        "",
        "**Checks**",
    ]
    for check in result["checks"]:
        lines.append(f"- {'PASS' if check['passed'] else 'FAIL'}: {check['name']} ({check['detail']})")
    if result["missing"]:
        lines.append(f"- Missing fields: {', '.join(result['missing'])}")
    lines += ["", "---", ""]
    with LOG_PATH.open("a", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    return True


# ---------------------------------------------------------------------------
# Streamlit UI
# ---------------------------------------------------------------------------
def init_state() -> None:
    st.session_state.setdefault("idx", 0)
    st.session_state.setdefault("results", {})
    if not LOG_PATH.exists():
        reset_log()


def show_result(result: dict[str, Any]) -> None:
    """Display extracted fields, line items, totals and checks."""
    f, a = result["fields"], result["amounts"]
    cur = f["currency"]
    col1, col2 = st.columns(2)
    col1.markdown(f"**Invoice no:** {f['invoice_number'] or '-'}  \n"
                  f"**Vendor:** {f['vendor'] or '-'}  \n**Bill to:** {f['bill_to'] or '-'}")
    col2.markdown(f"**Invoice date:** {f['invoice_date'] or '-'}  \n"
                  f"**Due date:** {f['due_date'] or '-'}  \n**Currency:** {cur or '-'}")
    if result["line_items"]:
        st.dataframe(pd.DataFrame([
            {"Description": i["description"], "Qty": qty_text(i["qty"]),
             "Unit price": money_text(i["unit_price"]), "Amount": money_text(i["amount"])}
            for i in result["line_items"]
        ]), hide_index=True)
    else:
        st.warning("No line items were found in this invoice.")
    rate = f" ({a['tax_rate']}%)" if a["tax_rate"] is not None else ""
    st.markdown(f"**Subtotal:** {money_text(a['subtotal'], cur)}  \n"
                f"**Discount:** {money_text(a['discount'], cur)}  \n"
                f"**Tax{rate}:** {money_text(a['tax'], cur)}  \n"
                f"**Total:** {money_text(a['total'], cur)}")
    for check in result["checks"]:
        st.caption(f"{'✅' if check['passed'] else '❌'} {check['name']} ({check['detail']})")
    if result["missing"]:
        st.warning("Missing fields: " + ", ".join(result["missing"]))
    if result["status"] == "OK":
        st.success("All checks passed. Saved to logs.md")
    else:
        st.warning("Needs review. Saved to logs.md with the failed checks.")


def summary_table() -> None:
    rows = [
        {"Source": name, "Invoice no": r["fields"]["invoice_number"], "Vendor": r["fields"]["vendor"],
         "Total": money_text(r["amounts"]["total"], r["fields"]["currency"]), "Status": r["status"]}
        for name, r in st.session_state.results.items()
    ]
    if rows:
        st.subheader("Processed so far")
        st.dataframe(pd.DataFrame(rows), hide_index=True)


def logs_viewer() -> None:
    log_text = LOG_PATH.read_text(encoding="utf-8") if LOG_PATH.exists() else ""
    with st.expander("View logs.md"):
        st.markdown(log_text)
    st.download_button("Download logs.md", data=log_text, file_name="logs.md", mime="text/markdown")


def sample_mode() -> None:
    total = len(SAMPLE_INVOICES)
    results = st.session_state.results
    idx = min(st.session_state.idx, total - 1)
    name, text = SAMPLE_INVOICES[idx]

    st.progress(len(results) / total, text=f"{len(results)} of {total} invoices processed")
    st.subheader(f"Invoice {idx + 1} of {total}")
    left, right = st.columns(2)
    with left:
        st.markdown("**AI-generated invoice data**")
        st.code(text, language=None)
    with right:
        st.markdown("**Extracted data**")
        if name not in results:
            if st.button("Extract and save to logs.md", type="primary"):
                result = extract_invoice(text)
                results[name] = result
                append_invoice_log(f"Invoice {idx + 1} of {total}", name, result)
                st.rerun()
            st.info("Click the button to extract this invoice.")
        else:
            show_result(results[name])

    if name in results:
        if idx < total - 1:
            if st.button("Next invoice"):
                st.session_state.idx = idx + 1
                st.rerun()
        else:
            st.success(f"All {total} invoices processed. Each one is saved separately in logs.md.")
    summary_table()


def upload_mode() -> None:
    uploaded = st.file_uploader("Upload one invoice (PDF or TXT, not CSV)", type=["pdf", "txt"])
    if uploaded is None:
        st.info("Upload an invoice to begin.")
        return
    try:
        text = read_invoice_text(uploaded.name, uploaded.getvalue())
    except ExtractionError as exc:
        st.error(str(exc))
        return
    left, right = st.columns(2)
    with left:
        st.markdown("**Text read from the file**")
        st.code(text, language=None)
    with right:
        st.markdown("**Extracted data**")
        key = f"upload::{uploaded.name}"
        if key not in st.session_state.results:
            if st.button("Extract and save to logs.md", type="primary"):
                result = extract_invoice(text)
                st.session_state.results[key] = result
                append_invoice_log("Uploaded invoice", uploaded.name, result)
                st.rerun()
        else:
            show_result(st.session_state.results[key])


def main() -> None:
    st.set_page_config(page_title="Invoice File Extraction", page_icon="🧾", layout="wide")
    init_state()
    st.title("🧾 Billing Invoice File Extraction")
    st.write("Five AI-generated sample invoices are shown one at a time. "
             "Each extracted invoice is saved separately in logs.md.")
    with st.sidebar:
        mode = st.radio("Source", ["5 sample invoices (one by one)", "Upload my own invoice"])
        if st.button("Start over (clears logs.md)"):
            st.session_state.idx = 0
            st.session_state.results = {}
            reset_log()
            st.rerun()
    if mode.startswith("5 sample"):
        sample_mode()
    else:
        upload_mode()
    logs_viewer()


if __name__ == "__main__":
    main()
