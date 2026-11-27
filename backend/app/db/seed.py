from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import SessionLocal
from app.models import (
    CashFlowEntry,
    Customer,
    FXExposure,
    FXRate,
    FinancialAlert,
    Invoice,
    TradeDocument,
)

BENCHMARK_DATE = date(2026, 10, 26)
BENCHMARK_SOURCE = "finora_prototype_benchmark"

SEED_CUSTOMERS: list[dict[str, Any]] = [
    {
        "name": "Northstar Retail",
        "country": "United States",
        "contact_email": "ap@northstar-retail.com",
        "default_currency": "USD",
        "payment_terms": "Net 30",
    },
    {
        "name": "Horizon Apparel LLC",
        "country": "United States",
        "contact_email": "finance@horizonapparel.com",
        "default_currency": "USD",
        "payment_terms": "Net 30",
    },
    {
        "name": "Baltic Fashion Ltd",
        "country": "United States",
        "contact_email": "accounts@balticfashion.com",
        "default_currency": "USD",
        "payment_terms": "Net 30",
    },
    {
        "name": "Alpine Imports",
        "country": "Germany",
        "contact_email": "buchhaltung@alpine-imports.de",
        "default_currency": "EUR",
        "payment_terms": "Net 30",
    },
    {
        "name": "Pacific Home Co",
        "country": "United States",
        "contact_email": "procurement@pacifichome.co",
        "default_currency": "USD",
        "payment_terms": "Net 30",
    },
    {
        "name": "Greenfield Trading",
        "country": "United Kingdom",
        "contact_email": "invoices@greenfieldtrading.co.uk",
        "default_currency": "GBP",
        "payment_terms": "Net 30",
    },
    {
        "name": "Nova Living",
        "country": "France",
        "contact_email": "comptabilite@novaliving.fr",
        "default_currency": "EUR",
        "payment_terms": "Net 30",
    },
    {
        "name": "Solstice Department Stores",
        "country": "United States",
        "contact_email": "vendorinvoices@solsticestores.com",
        "default_currency": "USD",
        "payment_terms": "Net 30",
    },
    {
        "name": "Kyoto Home Goods",
        "country": "United States",
        "contact_email": "payables@kyotohome.com",
        "default_currency": "USD",
        "payment_terms": "Net 35",
    },
    {
        "name": "Lyon Deco SA",
        "country": "France",
        "contact_email": "finance@lyondeco.fr",
        "default_currency": "EUR",
        "payment_terms": "Net 30",
    },
    {
        "name": "Cambridge Mills",
        "country": "United Kingdom",
        "contact_email": "accounts@cambridgemills.co.uk",
        "default_currency": "GBP",
        "payment_terms": "Net 30",
    },
]

SEED_FX_RATES: list[dict[str, Any]] = [
    {
        "base_currency": "USD",
        "quote_currency": "INR",
        "rate": Decimal("85.000000"),
        "effective_date": BENCHMARK_DATE,
        "source": BENCHMARK_SOURCE,
        "is_illustrative": True,
    },
    {
        "base_currency": "EUR",
        "quote_currency": "INR",
        "rate": Decimal("99.000000"),
        "effective_date": BENCHMARK_DATE,
        "source": BENCHMARK_SOURCE,
        "is_illustrative": True,
    },
    {
        "base_currency": "GBP",
        "quote_currency": "INR",
        "rate": Decimal("113.000000"),
        "effective_date": BENCHMARK_DATE,
        "source": BENCHMARK_SOURCE,
        "is_illustrative": True,
    },
]

SEED_FX_EXPOSURES: list[dict[str, Any]] = [
    {
        "currency": "USD",
        "symbol": "$",
        "exposure_amount": Decimal("58000.00"),
        "previous_exposure_amount": Decimal("52000.00"),
        "illustrative_rate": Decimal("85.000000"),
        "share_percent": Decimal("60.70"),
        "as_of_date": BENCHMARK_DATE,
        "notes": "Synthetic prototype snapshot aligned with Finora FX Risk module.",
    },
    {
        "currency": "EUR",
        "symbol": "€",
        "exposure_amount": Decimal("22000.00"),
        "previous_exposure_amount": Decimal("24000.00"),
        "illustrative_rate": Decimal("99.000000"),
        "share_percent": Decimal("26.80"),
        "as_of_date": BENCHMARK_DATE,
        "notes": "Synthetic prototype snapshot aligned with Finora FX Risk module.",
    },
    {
        "currency": "GBP",
        "symbol": "£",
        "exposure_amount": Decimal("9000.00"),
        "previous_exposure_amount": Decimal("7500.00"),
        "illustrative_rate": Decimal("113.000000"),
        "share_percent": Decimal("12.50"),
        "as_of_date": BENCHMARK_DATE,
        "notes": "Synthetic prototype snapshot aligned with Finora FX Risk module.",
    },
]

SEED_INVOICES: list[dict[str, Any]] = [
    {
        "external_id": "inv-1",
        "invoice_number": "INV-2026-089",
        "customer_name": "Northstar Retail",
        "currency": "USD",
        "amount": Decimal("12400.00"),
        "inr_equivalent_snapshot": Decimal("1054000.00"),
        "issue_date": date(2026, 9, 18),
        "due_date": date(2026, 10, 18),
        "status": "Overdue",
        "paid_at": None,
        "payment_terms": "Net 30",
        "description": "1,200 Organic Linen Bedspread sets — Batch #B-409",
        "shipping_reference": "EXP-2026-388 / Hanjin 4120",
    },
    {
        "external_id": "inv-2",
        "invoice_number": "INV-2026-082",
        "customer_name": "Horizon Apparel LLC",
        "currency": "USD",
        "amount": Decimal("3800.00"),
        "inr_equivalent_snapshot": Decimal("323000.00"),
        "issue_date": date(2026, 9, 12),
        "due_date": date(2026, 10, 12),
        "status": "Overdue",
        "paid_at": None,
        "payment_terms": "Net 30",
        "description": "450 Premium Cotton Twill fabrics (Navy & Sand)",
        "shipping_reference": "EXP-2026-372 / Maersk Line",
    },
    {
        "external_id": "inv-3",
        "invoice_number": "INV-2026-085",
        "customer_name": "Baltic Fashion Ltd",
        "currency": "USD",
        "amount": Decimal("2400.00"),
        "inr_equivalent_snapshot": Decimal("204000.00"),
        "issue_date": date(2026, 9, 15),
        "due_date": date(2026, 10, 15),
        "status": "Overdue",
        "paid_at": None,
        "payment_terms": "Net 30",
        "description": "300 Spun-dyed Jacquard weave samples",
        "shipping_reference": "EXP-2026-379 / MSC Cargo",
    },
    {
        "external_id": "inv-4",
        "invoice_number": "INV-2026-091",
        "customer_name": "Alpine Imports",
        "currency": "EUR",
        "amount": Decimal("8200.00"),
        "inr_equivalent_snapshot": Decimal("811800.00"),
        "issue_date": date(2026, 9, 28),
        "due_date": date(2026, 10, 28),
        "status": "Due soon",
        "paid_at": None,
        "payment_terms": "Net 30",
        "description": "800 Pure Khadi Tablecloth and Napkin sets",
        "shipping_reference": "EXP-2026-441 / CMA CGM",
    },
    {
        "external_id": "inv-5",
        "invoice_number": "INV-2026-094",
        "customer_name": "Pacific Home Co",
        "currency": "USD",
        "amount": Decimal("19500.00"),
        "inr_equivalent_snapshot": Decimal("1657500.00"),
        "issue_date": date(2026, 10, 2),
        "due_date": date(2026, 11, 2),
        "status": "Upcoming",
        "paid_at": None,
        "payment_terms": "Net 30",
        "description": "2,000 Woven Cotton Drapes — Natural Ecru",
        "shipping_reference": "EXP-2026-452 / ONE Line",
    },
    {
        "external_id": "inv-6",
        "invoice_number": "INV-2026-096",
        "customer_name": "Greenfield Trading",
        "currency": "GBP",
        "amount": Decimal("4800.00"),
        "inr_equivalent_snapshot": Decimal("542400.00"),
        "issue_date": date(2026, 10, 5),
        "due_date": date(2026, 11, 5),
        "status": "Upcoming",
        "paid_at": None,
        "payment_terms": "Net 30",
        "description": "600 Luxury Combed Cotton Towel Bales",
        "shipping_reference": "EXP-2026-460 / Hapag-Lloyd",
    },
    {
        "external_id": "inv-7",
        "invoice_number": "INV-2026-098",
        "customer_name": "Nova Living",
        "currency": "EUR",
        "amount": Decimal("6700.00"),
        "inr_equivalent_snapshot": Decimal("663300.00"),
        "issue_date": date(2026, 10, 9),
        "due_date": date(2026, 11, 9),
        "status": "Upcoming",
        "paid_at": None,
        "payment_terms": "Net 30",
        "description": "950 Embroidered Cushion Covers & Throws",
        "shipping_reference": "EXP-2026-465 / Cosco",
    },
    {
        "external_id": "inv-8",
        "invoice_number": "INV-2026-101",
        "customer_name": "Solstice Department Stores",
        "currency": "USD",
        "amount": Decimal("34000.00"),
        "inr_equivalent_snapshot": Decimal("2890000.00"),
        "issue_date": date(2026, 10, 22),
        "due_date": date(2026, 11, 22),
        "status": "Upcoming",
        "paid_at": None,
        "payment_terms": "Net 30",
        "description": "Bulk Holiday Bedding Collection — 3,500 units",
        "shipping_reference": "EXP-2026-480 / Maersk Line",
    },
    {
        "external_id": "inv-9",
        "invoice_number": "INV-2026-104",
        "customer_name": "Kyoto Home Goods",
        "currency": "USD",
        "amount": Decimal("22500.00"),
        "inr_equivalent_snapshot": Decimal("1912500.00"),
        "issue_date": date(2026, 10, 25),
        "due_date": date(2026, 11, 30),
        "status": "Upcoming",
        "paid_at": None,
        "payment_terms": "Net 35",
        "description": "Indigo Artisan Weave Panels — Export Consignment",
        "shipping_reference": "EXP-2026-489 / Evergreen Marine",
    },
    {
        "external_id": "inv-10",
        "invoice_number": "INV-2026-074",
        "customer_name": "Lyon Deco SA",
        "currency": "EUR",
        "amount": Decimal("5400.00"),
        "inr_equivalent_snapshot": Decimal("534600.00"),
        "issue_date": date(2026, 9, 5),
        "due_date": date(2026, 10, 5),
        "status": "Paid",
        "paid_at": datetime(2026, 10, 5, 10, 0, tzinfo=timezone.utc),
        "payment_terms": "Net 30",
        "description": "500 Linen Table Runners (Bespoke Pattern)",
        "shipping_reference": "EXP-2026-350 / CMA CGM",
    },
    {
        "external_id": "inv-11",
        "invoice_number": "INV-2026-071",
        "customer_name": "Cambridge Mills",
        "currency": "GBP",
        "amount": Decimal("3200.00"),
        "inr_equivalent_snapshot": Decimal("361600.00"),
        "issue_date": date(2026, 9, 2),
        "due_date": date(2026, 10, 2),
        "status": "Paid",
        "paid_at": datetime(2026, 10, 2, 10, 0, tzinfo=timezone.utc),
        "payment_terms": "Net 30",
        "description": "Woven Cotton Yarn Sample Cones (Grade A)",
        "shipping_reference": "EXP-2026-342 / Hapag-Lloyd",
    },
]

SEED_CASH_FLOW_ENTRIES: list[dict[str, Any]] = [
    {
        "month_code": "m1",
        "period_start": date(2026, 11, 1),
        "label": "Month 1 (Nov 2026)",
        "short_label": "Nov 2026",
        "currency": "INR",
        "opening_balance": Decimal("2480000.00"),
        "inflows": Decimal("1800000.00"),
        "outflows": Decimal("1500000.00"),
        "notes": "Steady shipments; Northstar & Alpine settlements anticipated",
    },
    {
        "month_code": "m2",
        "period_start": date(2026, 12, 1),
        "label": "Month 2 (Dec 2026)",
        "short_label": "Dec 2026",
        "currency": "INR",
        "opening_balance": Decimal("2780000.00"),
        "inflows": Decimal("2200000.00"),
        "outflows": Decimal("1700000.00"),
        "notes": "Q4 holiday retail deliveries; strong collection cycle",
    },
    {
        "month_code": "m3",
        "period_start": date(2027, 1, 1),
        "label": "Month 3 (Jan 2027)",
        "short_label": "Jan 2027",
        "currency": "INR",
        "opening_balance": Decimal("3280000.00"),
        "inflows": Decimal("1900000.00"),
        "outflows": Decimal("2000000.00"),
        "notes": "Raw cotton procurement & annual factory maintenance payments exceed collections by ₹1.0L",
    },
    {
        "month_code": "m4",
        "period_start": date(2027, 2, 1),
        "label": "Month 4 (Feb 2027)",
        "short_label": "Feb 2027",
        "currency": "INR",
        "opening_balance": Decimal("3180000.00"),
        "inflows": Decimal("2500000.00"),
        "outflows": Decimal("1800000.00"),
        "notes": "Spring season export order dispatches begin",
    },
    {
        "month_code": "m5",
        "period_start": date(2027, 3, 1),
        "label": "Month 5 (Mar 2027)",
        "short_label": "Mar 2027",
        "currency": "INR",
        "opening_balance": Decimal("3880000.00"),
        "inflows": Decimal("2700000.00"),
        "outflows": Decimal("2100000.00"),
        "notes": "Fiscal year-end receivables realization peak",
    },
    {
        "month_code": "m6",
        "period_start": date(2027, 4, 1),
        "label": "Month 6 (Apr 2027)",
        "short_label": "Apr 2027",
        "currency": "INR",
        "opening_balance": Decimal("4480000.00"),
        "inflows": Decimal("2400000.00"),
        "outflows": Decimal("1900000.00"),
        "notes": "New fiscal cycle opening purchase orders",
    },
]

SEED_DOCUMENTS: list[dict[str, Any]] = [
    {
        "external_id": "doc-1",
        "name": "Certificate of Origin",
        "doc_type": "Regulatory / Trade Preference",
        "customer_name": "Alpine Imports",
        "invoice_external_id": "inv-4",
        "shipment_ref": "EXP-2026-441",
        "origin_port": "Mundra Port (INMUN)",
        "destination_port": "Hamburg (DEHAM)",
        "status": "Missing",
        "last_updated": date(2026, 10, 24),
        "deadline_date": date(2026, 10, 29),
        "issuing_authority": "Export Inspection Council of India (EIC)",
        "notes": "Awaiting Chamber of Commerce seal. Consignment arrives in Hamburg in 3 days; customs clearance will stall without original document.",
    },
    {
        "external_id": "doc-2",
        "name": "Export Declaration Form (Shipping Bill)",
        "doc_type": "Customs Clearance",
        "customer_name": "Greenfield Trading",
        "invoice_external_id": "inv-6",
        "shipment_ref": "EXP-2026-460",
        "origin_port": "Nhava Sheva (INNSA)",
        "destination_port": "Felixstowe (GBFXT)",
        "status": "Pending",
        "last_updated": date(2026, 10, 25),
        "deadline_date": date(2026, 11, 2),
        "issuing_authority": "Indian Customs ICEGATE",
        "notes": "Draft bill uploaded by customs clearing agent. Pending electronic verification of HS code 5208.52.",
    },
    {
        "external_id": "doc-3",
        "name": "Inspection Certificate",
        "doc_type": "Quality Assurance",
        "customer_name": "Nova Living",
        "invoice_external_id": "inv-7",
        "shipment_ref": "EXP-2026-465",
        "origin_port": "Mundra Port (INMUN)",
        "destination_port": "Le Havre (FRLEH)",
        "status": "Pending",
        "last_updated": date(2026, 10, 23),
        "deadline_date": date(2026, 11, 4),
        "issuing_authority": "SGS India Pvt Ltd",
        "notes": "Final tensile strength test complete; awaiting signed quality conformity certificate from laboratory.",
    },
    {
        "external_id": "doc-4",
        "name": "Commercial Invoice #INV-2026-089",
        "doc_type": "Financial / Commercial",
        "customer_name": "Northstar Retail",
        "invoice_external_id": "inv-1",
        "shipment_ref": "EXP-2026-388",
        "origin_port": "Mundra Port (INMUN)",
        "destination_port": "Long Beach (USLGB)",
        "status": "Complete",
        "last_updated": date(2026, 9, 18),
        "deadline_date": date(2026, 10, 18),
        "issuing_authority": "Meridian Textiles Pvt Ltd",
        "notes": "Stamped and signed. Delivered to buyer bank via documentary collection.",
    },
    {
        "external_id": "doc-5",
        "name": "Ocean Bill of Lading (B/L)",
        "doc_type": "Title / Transport",
        "customer_name": "Northstar Retail",
        "invoice_external_id": "inv-1",
        "shipment_ref": "EXP-2026-388",
        "origin_port": "Mundra Port (INMUN)",
        "destination_port": "Long Beach (USLGB)",
        "status": "Complete",
        "last_updated": date(2026, 9, 22),
        "deadline_date": date(2026, 10, 18),
        "issuing_authority": "Hanjin Shipping / Agent",
        "notes": "Clean on board original bill released to consignee bank.",
    },
    {
        "external_id": "doc-6",
        "name": "Marine Cargo Insurance Policy",
        "doc_type": "Insurance",
        "customer_name": "Pacific Home Co",
        "invoice_external_id": "inv-5",
        "shipment_ref": "EXP-2026-452",
        "origin_port": "Nhava Sheva (INNSA)",
        "destination_port": "Los Angeles (USLAX)",
        "status": "Complete",
        "last_updated": date(2026, 10, 2),
        "deadline_date": date(2026, 11, 2),
        "issuing_authority": "New India Assurance Co",
        "notes": "Institute Cargo Clauses (A) cover all risks up to 110% of CIF invoice value.",
    },
    {
        "external_id": "doc-7",
        "name": "Packing List & Weight Slip",
        "doc_type": "Logistics",
        "customer_name": "Alpine Imports",
        "invoice_external_id": "inv-4",
        "shipment_ref": "EXP-2026-441",
        "origin_port": "Mundra Port (INMUN)",
        "destination_port": "Hamburg (DEHAM)",
        "status": "Complete",
        "last_updated": date(2026, 9, 28),
        "deadline_date": date(2026, 10, 28),
        "issuing_authority": "Meridian Dispatch Warehouse",
        "notes": "Gross weight 4,210 kg, tare 320 kg across 24 palletized cartons.",
    },
]

SEED_ALERTS: list[dict[str, Any]] = [
    {
        "external_id": "alert-1",
        "alert_type": "overdue",
        "urgency": "high",
        "title": "Overdue payment from Northstar Retail",
        "what_happened": "Invoice #INV-2026-089 ($12,400 USD) was due on 18 Oct 2026 and is now 8 days overdue.",
        "why_it_matters": "Delayed international receipts compress working capital and increase receivables aging risk across open export orders.",
        "what_to_do_next": "Review invoice details, confirm arrival of goods in Long Beach, and issue a structured payment follow-up notice.",
        "action_label": "View invoice",
        "target_tab": "invoices",
        "invoice_external_id": "inv-1",
        "document_external_id": None,
    },
    {
        "external_id": "alert-2",
        "alert_type": "fx",
        "urgency": "medium",
        "title": "Increased foreign currency exposure",
        "what_happened": "The company's recorded foreign-currency exposure increased by +8.4% compared with the previous month's review to $84,200 USD equivalent.",
        "why_it_matters": "Recent volatility in USD/INR and EUR/INR rates exposes open receivables to unexpected margin compression upon conversion.",
        "what_to_do_next": "Review currency breakdown by currency pair and assess forward hedge coverage in the FX Risk module.",
        "action_label": "Review exposure",
        "target_tab": "fx-risk",
        "invoice_external_id": None,
        "document_external_id": None,
    },
    {
        "external_id": "alert-3",
        "alert_type": "document",
        "urgency": "high",
        "title": "Missing trade document: Certificate of Origin",
        "what_happened": "Export shipment #EXP-2026-441 to Alpine Imports is awaiting an endorsed Certificate of Origin.",
        "why_it_matters": "Without the preferential tariff certificate, the German buyer faces standard third-country duties and Hamburg port clearance will be held up.",
        "what_to_do_next": "Review the document record and request expedited endorsement from the regional Export Inspection Council.",
        "action_label": "View documents",
        "target_tab": "documents",
        "invoice_external_id": "inv-4",
        "document_external_id": "doc-1",
    },
]


def seed_database(db: Session) -> dict[str, dict[str, int]]:
    """Idempotently populate Finora baseline data without overwriting existing records."""
    summary: dict[str, dict[str, int]] = {
        "customers": {"inserted": 0, "skipped": 0},
        "fx_rates": {"inserted": 0, "skipped": 0},
        "fx_exposures": {"inserted": 0, "skipped": 0},
        "invoices": {"inserted": 0, "skipped": 0},
        "cash_flow_entries": {"inserted": 0, "skipped": 0},
        "trade_documents": {"inserted": 0, "skipped": 0},
        "financial_alerts": {"inserted": 0, "skipped": 0},
    }

    customer_by_name: dict[str, Customer] = {
        c.name: c for c in db.scalars(select(Customer)).all()
    }
    for row in SEED_CUSTOMERS:
        if row["name"] in customer_by_name:
            summary["customers"]["skipped"] += 1
            continue
        customer = Customer(**row)
        db.add(customer)
        db.flush()
        customer_by_name[customer.name] = customer
        summary["customers"]["inserted"] += 1

    existing_rates = {
        (r.base_currency, r.quote_currency, r.effective_date, r.source)
        for r in db.scalars(select(FXRate)).all()
    }
    for row in SEED_FX_RATES:
        key = (row["base_currency"], row["quote_currency"], row["effective_date"], row["source"])
        if key in existing_rates:
            summary["fx_rates"]["skipped"] += 1
            continue
        db.add(FXRate(**row))
        existing_rates.add(key)
        summary["fx_rates"]["inserted"] += 1

    existing_exposures = {
        (e.currency, e.as_of_date) for e in db.scalars(select(FXExposure)).all()
    }
    for row in SEED_FX_EXPOSURES:
        key = (row["currency"], row["as_of_date"])
        if key in existing_exposures:
            summary["fx_exposures"]["skipped"] += 1
            continue
        db.add(FXExposure(**row))
        existing_exposures.add(key)
        summary["fx_exposures"]["inserted"] += 1

    invoice_by_ext_id: dict[str, Invoice] = {
        inv.external_id: inv for inv in db.scalars(select(Invoice)).all()
    }
    for row in SEED_INVOICES:
        if row["external_id"] in invoice_by_ext_id:
            summary["invoices"]["skipped"] += 1
            continue
        customer = customer_by_name[row["customer_name"]]
        invoice = Invoice(
            external_id=row["external_id"],
            invoice_number=row["invoice_number"],
            customer_id=customer.id,
            currency=row["currency"],
            amount=row["amount"],
            inr_equivalent_snapshot=row["inr_equivalent_snapshot"],
            issue_date=row["issue_date"],
            due_date=row["due_date"],
            status=row["status"],
            paid_at=row["paid_at"],
            payment_terms=row["payment_terms"],
            description=row["description"],
            shipping_reference=row["shipping_reference"],
        )
        db.add(invoice)
        db.flush()
        invoice_by_ext_id[invoice.external_id] = invoice
        summary["invoices"]["inserted"] += 1

    existing_cash_flow_codes = {
        c.month_code for c in db.scalars(select(CashFlowEntry)).all()
    }
    for row in SEED_CASH_FLOW_ENTRIES:
        if row["month_code"] in existing_cash_flow_codes:
            summary["cash_flow_entries"]["skipped"] += 1
            continue
        db.add(CashFlowEntry(**row))
        existing_cash_flow_codes.add(row["month_code"])
        summary["cash_flow_entries"]["inserted"] += 1

    doc_by_ext_id: dict[str, TradeDocument] = {
        d.external_id: d for d in db.scalars(select(TradeDocument)).all()
    }
    for row in SEED_DOCUMENTS:
        if row["external_id"] in doc_by_ext_id:
            summary["trade_documents"]["skipped"] += 1
            continue
        customer = customer_by_name[row["customer_name"]]
        linked_invoice = invoice_by_ext_id.get(row["invoice_external_id"])
        doc = TradeDocument(
            external_id=row["external_id"],
            customer_id=customer.id,
            invoice_id=linked_invoice.id if linked_invoice else None,
            name=row["name"],
            doc_type=row["doc_type"],
            shipment_ref=row["shipment_ref"],
            origin_port=row["origin_port"],
            destination_port=row["destination_port"],
            status=row["status"],
            last_updated=row["last_updated"],
            deadline_date=row["deadline_date"],
            issuing_authority=row["issuing_authority"],
            notes=row["notes"],
        )
        db.add(doc)
        db.flush()
        doc_by_ext_id[doc.external_id] = doc
        summary["trade_documents"]["inserted"] += 1

    existing_alert_ext_ids = {
        a.external_id for a in db.scalars(select(FinancialAlert)).all()
    }
    for row in SEED_ALERTS:
        if row["external_id"] in existing_alert_ext_ids:
            summary["financial_alerts"]["skipped"] += 1
            continue
        linked_invoice = (
            invoice_by_ext_id.get(row["invoice_external_id"])
            if row["invoice_external_id"]
            else None
        )
        linked_doc = (
            doc_by_ext_id.get(row["document_external_id"])
            if row["document_external_id"]
            else None
        )
        alert = FinancialAlert(
            external_id=row["external_id"],
            alert_type=row["alert_type"],
            urgency=row["urgency"],
            title=row["title"],
            what_happened=row["what_happened"],
            why_it_matters=row["why_it_matters"],
            what_to_do_next=row["what_to_do_next"],
            action_label=row["action_label"],
            target_tab=row["target_tab"],
            invoice_id=linked_invoice.id if linked_invoice else None,
            document_id=linked_doc.id if linked_doc else None,
            is_resolved=False,
            resolved_at=None,
        )
        db.add(alert)
        existing_alert_ext_ids.add(row["external_id"])
        summary["financial_alerts"]["inserted"] += 1

    db.commit()
    return summary


def main() -> None:
    """CLI entrypoint for idempotent database seeding."""
    with SessionLocal() as db:
        result = seed_database(db)
    print("Seed completed:", result)


if __name__ == "__main__":
    main()
