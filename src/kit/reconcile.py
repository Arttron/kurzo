import dataclasses
from decimal import Decimal, ROUND_HALF_UP
from typing import List

from kit.models import Order, Certificate, Invoice, Discrepancy, OrderResult, Line
from kit.numbers import normalize_order_no


# Helper key function

def _key(name: str) -> str:
    """Return a normalized key for a line name."""
    return " ".join(name.casefold().split())


# Helper aggregate function

def _aggregate(lines: List[Line]) -> dict[str, tuple[str, Decimal, Decimal]]:
    """Aggregate lines by normalized key.
    Returns mapping key -> (display_name, total_qty, total_amount)."""
    agg: dict[str, tuple[str, Decimal, Decimal]] = {}
    for line in lines:
        k = _key(line.name)
        if k not in agg:
            agg[k] = (line.name, Decimal(0), Decimal(0))
        display, qty, amt = agg[k]
        agg[k] = (display, qty + line.qty, amt + line.amount)
    return agg



import dataclasses

def _sources(lines) -> dict[str, str]:
    """Map normalized key to source of first line with that key."""
    sources: dict[str, str] = {}
    for line in lines:
        k = _key(line.name)
        sources.setdefault(k, line.source)
    return sources

def _attach_sources(discrepancies, order, cert, inv) -> list[Discrepancy]:
    """Attach source information to discrepancies based on kind."""
    o = _sources(order.lines) if order else {}
    c = _sources(cert.lines) if cert else {}
    i = _sources(inv.lines) if inv else {}
    updated: list[Discrepancy] = []
    for d in discrepancies:
        if d.line is None:
            updated.append(d)
            continue
        k = _key(d.line)
        expected_src = ""
        actual_src = ""
        if d.kind == "quantity_mismatch":
            expected_src = o.get(k, "")
            actual_src = c.get(k, "")
        elif d.kind == "line_missing_in_certificate":
            expected_src = o.get(k, "")
            actual_src = ""
        elif d.kind == "line_not_in_order":
            expected_src = ""
            actual_src = c.get(k, "")
        elif d.kind == "amount_mismatch":
            expected_src = c.get(k, "")
            actual_src = i.get(k, "")
        elif d.kind == "line_missing_in_invoice":
            expected_src = c.get(k, "")
            actual_src = ""
        elif d.kind == "line_not_in_certificate":
            expected_src = ""
            actual_src = i.get(k, "")
        else:
            expected_src = ""
            actual_src = ""
        updated.append(dataclasses.replace(d, expected_source=expected_src, actual_source=actual_src))
    return updated

def reconcile(
    orders: List[Order],
    certificates: List[Certificate],
    invoices: List[Invoice],
    vat_rate: Decimal = Decimal("0.21"),
    tolerance: Decimal = Decimal("0.01"),
) -> List[OrderResult]:
    """Reconcile orders with certificates and invoices.

    Returns a list of OrderResult objects in the order of the input orders.
    """
    results: List[OrderResult] = []

    # Build lookup maps by normalized order number
    cert_by_order: dict[str, Certificate] = {}
    for cert in certificates:
        cert_by_order.setdefault(normalize_order_no(cert.order_no), cert)
    inv_by_order: dict[str, Invoice] = {}
    for inv in invoices:
        inv_by_order.setdefault(normalize_order_no(inv.order_no), inv)

    for order in orders:
        order_no = normalize_order_no(order.number)
        cert = cert_by_order.get(order_no)
        inv = inv_by_order.get(order_no)
        discrepancies: List[Discrepancy] = []
        status = "matched"

        # Missing certificate
        if not cert:
            discrepancies.append(
                Discrepancy(
                    kind="missing_certificate",
                    line=None,
                    expected=None,
                    actual=None,
                    difference=None,
                    message=f"No work completion certificate for order {order_no}",
                )
            )
            status = "missing_certificate"
        # Missing invoice
        if not inv:
            discrepancies.append(
                Discrepancy(
                    kind="missing_invoice",
                    line=None,
                    expected=None,
                    actual=None,
                    difference=None,
                    message=f"No invoice for order {order_no}",
                )
            )
            if status != "missing_certificate":
                status = "missing_invoice"

        # Compare order lines vs certificate lines
        if cert:
            order_agg = _aggregate(order.lines)
            cert_agg = _aggregate(cert.lines)
            # Lines in order but missing in certificate
            for k, (display, order_qty, _) in order_agg.items():
                if k not in cert_agg:
                    discrepancies.append(
                        Discrepancy(
                            kind="line_missing_in_certificate",
                            line=display,
                            expected=order_qty,
                            actual=None,
                            difference=None,
                            message=f"Line '{display}' missing in certificate: expected quantity {order_qty}",
                        )
                    )
                else:
                    _, cert_qty, _ = cert_agg[k]
                    if cert_qty != order_qty:
                        diff = cert_qty - order_qty
                        discrepancies.append(
                            Discrepancy(
                                kind="quantity_mismatch",
                                line=display,
                                expected=order_qty,
                                actual=cert_qty,
                                difference=diff,
                                message=f"Quantity mismatch for line '{display}': expected {order_qty}, got {cert_qty}",
                            )
                        )
            # Lines in certificate but not in order
            for k, (display, cert_qty, _) in cert_agg.items():
                if k not in order_agg:
                    discrepancies.append(
                        Discrepancy(
                            kind="line_not_in_order",
                            line=display,
                            expected=None,
                            actual=cert_qty,
                            difference=None,
                            message=f"Line '{display}' present in certificate but not in order: quantity {cert_qty}",
                        )
                    )

        # Compare certificate lines vs invoice lines (amounts only)
        if cert and inv:
            cert_agg = _aggregate(cert.lines)
            inv_agg = _aggregate(inv.lines)
            # Certificate lines missing in invoice
            for k, (display, _, cert_amount) in cert_agg.items():
                if k not in inv_agg:
                    discrepancies.append(
                        Discrepancy(
                            kind="line_missing_in_invoice",
                            line=display,
                            expected=cert_amount,
                            actual=None,
                            difference=None,
                            message=f"Line '{display}' missing in invoice: expected amount {cert_amount}",
                        )
                    )
            # Invoice lines missing in certificate
            for k, (display, _, inv_amount) in inv_agg.items():
                if k not in cert_agg:
                    discrepancies.append(
                        Discrepancy(
                            kind="line_not_in_certificate",
                            line=display,
                            expected=None,
                            actual=inv_amount,
                            difference=None,
                            message=f"Line '{display}' present in invoice but not in certificate: amount {inv_amount}",
                        )
                    )
            # Lines present in both: compare amounts
            for k, (display, _, cert_amount) in cert_agg.items():
                if k in inv_agg:
                    _, _, inv_amount = inv_agg[k]
                    if abs(inv_amount - cert_amount) > tolerance:
                        diff = inv_amount - cert_amount
                        discrepancies.append(
                            Discrepancy(
                                kind="amount_mismatch",
                                line=display,
                                expected=cert_amount,
                                actual=inv_amount,
                                difference=diff,
                                message=f"Amount mismatch for line '{display}': expected {cert_amount}, got {inv_amount}",
                            )
                        )

        # VAT and total checks on invoice
        if inv:
            expected_vat = (inv.net * vat_rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if abs(inv.vat - expected_vat) > tolerance:
                diff = inv.vat - expected_vat
                discrepancies.append(
                    Discrepancy(
                        kind="vat_mismatch",
                        line=None,
                        expected=expected_vat,
                        actual=inv.vat,
                        difference=diff,
                        message=f"VAT mismatch: expected {expected_vat}, got {inv.vat}",
                    )
                )
            expected_total = inv.net + inv.vat
            if abs(inv.total - expected_total) > tolerance:
                diff = inv.total - expected_total
                discrepancies.append(
                    Discrepancy(
                        kind="total_mismatch",
                        line=None,
                        expected=expected_total,
                        actual=inv.total,
                        difference=diff,
                        message=f"Total mismatch: expected {expected_total}, got {inv.total}",
                    )
                )

        # Final status determination
        if status == "matched" and discrepancies:
            status = "discrepancy"

        discrepancies = _attach_sources(discrepancies, order, cert, inv)
        results.append(OrderResult(order_no=order_no, status=status, discrepancies=discrepancies))

    return results
