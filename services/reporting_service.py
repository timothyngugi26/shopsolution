
from datetime import datetime, UTC
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func

from extensions import db
from models import (
    Product,
    Batch,
    Delivery,
    StockMovement,
    Sale,
    SaleItem,
)


# ---------------------------------------------------------
# SHARED HELPERS
# ---------------------------------------------------------

KENYA_TIMEZONE = ZoneInfo("Africa/Nairobi")


def _utc_now():
    """Return naive UTC time, matching the existing database."""
    return datetime.now(UTC).replace(tzinfo=None)


def _validate_period(start_utc, end_utc):
    """Validate a reporting period. Start inclusive, end exclusive."""

    if not isinstance(start_utc, datetime):
        raise ValueError("start_utc must be a datetime.")

    if not isinstance(end_utc, datetime):
        raise ValueError("end_utc must be a datetime.")

    if start_utc.tzinfo is not None or end_utc.tzinfo is not None:
        raise ValueError(
            "Please provide naive UTC datetimes, not timezone-aware datetimes."
        )

    if start_utc >= end_utc:
        raise ValueError("The start date must be earlier than the end date.")


def _decimal(value):
    """Convert a value into Decimal safely."""
    if value is None:
        return Decimal("0")
    return Decimal(str(value))


def _decimal_string(value):
    """Convert database numeric values into JSON-friendly strings."""
    return str(_decimal(value))


def _format_datetime(value):
    """Format a stored UTC timestamp without changing its value."""
    if value is None:
        return None
    return value.isoformat() + "Z"


def _format_nairobi_datetime(value):
    """
    Convert a stored UTC timestamp into Kenya local time.

    The database continues storing naive UTC timestamps.
    This function only changes the display representation.
    """

    if value is None:
        return None

    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    else:
        value = value.astimezone(UTC)

    return value.astimezone(KENYA_TIMEZONE).isoformat()


def _product_name(product):
    return f"{product.brand} {product.name}"


def _get_base_quantity(item, product):
    """
    Determine the quantity of a sale item in the product's base unit.

    Returns None when a reliable conversion is unavailable.
    """

    if item.base_quantity is not None:
        return _decimal(item.base_quantity)

    if item.conversion_factor is not None:
        return (
            _decimal(item.quantity)
            * _decimal(item.conversion_factor)
        )

    if (
        item.unit_name
        and product.unit
        and item.unit_name.strip().lower()
        == product.unit.strip().lower()
    ):
        return _decimal(item.quantity)

    return None


# ---------------------------------------------------------
# 1. CURRENT STOCK REPORT
# ---------------------------------------------------------

def get_current_stock():
    """
    Return current stock balance for every registered product.

    Stock is calculated from the stock movement ledger.
    Positive movements increase stock.
    Negative movements decrease stock.
    """

    generated_at = _utc_now()

    results = (
        db.session.query(
            Product.id,
            Product.code,
            Product.brand,
            Product.name,
            Product.unit,
            func.coalesce(
                func.sum(StockMovement.quantity_delta),
                0
            ).label("stock_balance")
        )
        .outerjoin(Batch, Batch.product_id == Product.id)
        .outerjoin(
            StockMovement,
            StockMovement.batch_id == Batch.id
        )
        .group_by(
            Product.id,
            Product.code,
            Product.brand,
            Product.name,
            Product.unit
        )
        .order_by(Product.brand, Product.name)
        .all()
    )

    products = []

    for row in results:
        products.append({
            "product_id": row.id,
            "product_code": row.code,
            "product_name": f"{row.brand} {row.name}",
            "base_unit": row.unit,
            "available_stock": _decimal_string(row.stock_balance),
        })

    return {
        "report_type": "current_stock",
        "stock_position": "current_at_report_generation",
        "generated_at_utc": _format_datetime(generated_at),
        "generated_at_nairobi": _format_nairobi_datetime(generated_at),
        "total_products": len(products),
        "products": products,
    }


# ---------------------------------------------------------
# 2. SALES SUMMARY
# ---------------------------------------------------------

def get_sales_summary(start_utc, end_utc):
    """
    Summarize sales within a selected UTC date range.

    Revenue comes from recorded sale totals.
    This report does not calculate profit.

    Quantities are reported in both:
    - Selling units (cartons, packets, pieces, etc.)
    - Base units (the units used by inventory)
    """

    _validate_period(start_utc, end_utc)

    generated_at = _utc_now()

    sales = (
        Sale.query
        .filter(
            Sale.created_at >= start_utc,
            Sale.created_at < end_utc
        )
        .order_by(Sale.created_at.asc())
        .all()
    )

    total_revenue = sum(
        (_decimal(sale.total_amount) for sale in sales),
        Decimal("0")
    )

    sale_ids = [sale.id for sale in sales]
    product_sales = []

    if sale_ids:
        rows = (
            db.session.query(
                Product.id,
                Product.brand,
                Product.name,
                Product.unit,
                SaleItem.unit_name,
                func.sum(SaleItem.quantity).label("quantity_sold"),
                func.sum(SaleItem.subtotal).label("revenue")
            )
            .join(Batch, Batch.product_id == Product.id)
            .join(SaleItem, SaleItem.batch_id == Batch.id)
            .filter(SaleItem.sale_id.in_(sale_ids))
            .group_by(
                Product.id,
                Product.brand,
                Product.name,
                Product.unit,
                SaleItem.unit_name
            )
            .order_by(Product.brand, Product.name)
            .all()
        )

        for row in rows:
            items = (
                db.session.query(SaleItem)
                .join(Batch, Batch.id == SaleItem.batch_id)
                .filter(
                    Batch.product_id == row.id,
                    SaleItem.sale_id.in_(sale_ids)
                )
                .filter(
                    SaleItem.unit_name == row.unit_name
                )
                .all()
            )

            base_quantity = Decimal("0")
            unknown_base_quantity_count = 0

            for item in items:
                item_base_quantity = _get_base_quantity(
                    item,
                    type("ProductUnit", (), {"unit": row.unit})()
                )

                if item_base_quantity is None:
                    unknown_base_quantity_count += 1
                else:
                    base_quantity += item_base_quantity

            product_sales.append({
                "product_id": row.id,
                "product_name": f"{row.brand} {row.name}",
                "base_unit": row.unit,
                "selling_unit": row.unit_name,
                "quantity_sold": _decimal_string(row.quantity_sold),
                "base_quantity_sold": (
                    None
                    if unknown_base_quantity_count
                    else _decimal_string(base_quantity)
                ),
                "known_base_quantity_sold": _decimal_string(base_quantity),
                "unknown_base_quantity_items": unknown_base_quantity_count,
                "base_quantity_complete": (
                    unknown_base_quantity_count == 0
                ),
                "revenue": _decimal_string(row.revenue),
            })

    return {
        "report_type": "sales_summary",
        "period": {
            "start_utc": _format_datetime(start_utc),
            "end_utc_exclusive": _format_datetime(end_utc),
        },
        "generated_at_utc": _format_datetime(generated_at),
        "generated_at_nairobi": _format_nairobi_datetime(generated_at),
        "number_of_sales": len(sales),
        "total_revenue": _decimal_string(total_revenue),
        "sales": [
            {
                "sale_id": sale.id,
                "sale_code": sale.sale_code,
                "attendant": sale.attendant_name,
                "payment_method": sale.payment_method,
                "total_amount": _decimal_string(sale.total_amount),
                "created_at_utc": _format_datetime(sale.created_at),
                "created_at_nairobi": _format_nairobi_datetime(
                    sale.created_at
                ),
            }
            for sale in sales
        ],
        "product_sales": product_sales,
    }


# ---------------------------------------------------------
# 3. STOCK ADJUSTMENTS REPORT
# ---------------------------------------------------------

def get_stock_adjustments(start_utc, end_utc):
    """
    Report stock adjustments such as damage, expiry and loss.
    """

    _validate_period(start_utc, end_utc)

    generated_at = _utc_now()

    rows = (
        db.session.query(StockMovement, Product)
        .join(Batch, Batch.id == StockMovement.batch_id)
        .join(Product, Product.id == Batch.product_id)
        .filter(
            StockMovement.movement_type == "adjustment",
            StockMovement.created_at >= start_utc,
            StockMovement.created_at < end_utc
        )
        .order_by(StockMovement.created_at.asc())
        .all()
    )

    adjustments = []
    total_increase = Decimal("0")
    total_decrease = Decimal("0")

    for movement, product in rows:
        quantity = _decimal(movement.quantity_delta)

        if quantity > 0:
            total_increase += quantity
        else:
            total_decrease += abs(quantity)

        adjustments.append({
            "movement_id": movement.id,
            "product_name": _product_name(product),
            "product_code": product.code,
            "base_unit": product.unit,
            "adjustment_type": movement.movement_type,
            "quantity_change": _decimal_string(quantity),
            "reason": movement.reason,
            "created_at_utc": _format_datetime(movement.created_at),
            "created_at_nairobi": _format_nairobi_datetime(
                movement.created_at
            ),
        })

    return {
        "report_type": "stock_adjustments",
        "period": {
            "start_utc": _format_datetime(start_utc),
            "end_utc_exclusive": _format_datetime(end_utc),
        },
        "generated_at_utc": _format_datetime(generated_at),
        "generated_at_nairobi": _format_nairobi_datetime(generated_at),
        "number_of_adjustments": len(adjustments),
        "total_stock_increased": _decimal_string(total_increase),
        "total_stock_decreased": _decimal_string(total_decrease),
        "adjustments": adjustments,
    }


# ---------------------------------------------------------
# 4. DELIVERY SUMMARY
# ---------------------------------------------------------

def get_delivery_summary(start_utc, end_utc):
    """Summarize stock deliveries received during a period."""

    _validate_period(start_utc, end_utc)

    generated_at = _utc_now()

    rows = (
        db.session.query(Delivery, Product)
        .join(Batch, Batch.id == Delivery.batch_id)
        .join(Product, Product.id == Batch.product_id)
        .filter(
            Delivery.received_at >= start_utc,
            Delivery.received_at < end_utc
        )
        .order_by(Delivery.received_at.asc())
        .all()
    )

    deliveries = []
    total_delivery_cost = Decimal("0")
    total_base_quantity = Decimal("0")

    for delivery, product in rows:
        total_delivery_cost += _decimal(delivery.total_cost)
        total_base_quantity += _decimal(delivery.quantity)

        deliveries.append({
            "delivery_id": delivery.id,
            "delivery_code": delivery.delivery_code,
            "product_name": _product_name(product),
            "product_code": product.code,
            "supplier": delivery.supplier,
            "quantity_received": _decimal_string(
                delivery.quantity_received
            ),
            "received_unit": delivery.unit_name,
            "base_quantity_received": _decimal_string(
                delivery.quantity
            ),
            "base_unit": product.unit,
            "unit_cost": _decimal_string(delivery.unit_cost),
            "total_cost": _decimal_string(delivery.total_cost),
            "received_at_utc": _format_datetime(delivery.received_at),
            "received_at_nairobi": _format_nairobi_datetime(
                delivery.received_at
            ),
        })

    return {
        "report_type": "delivery_summary",
        "period": {
            "start_utc": _format_datetime(start_utc),
            "end_utc_exclusive": _format_datetime(end_utc),
        },
        "generated_at_utc": _format_datetime(generated_at),
        "generated_at_nairobi": _format_nairobi_datetime(generated_at),
        "number_of_deliveries": len(deliveries),
        "total_base_quantity_received": _decimal_string(
            total_base_quantity
        ),
        "total_delivery_cost": _decimal_string(total_delivery_cost),
        "deliveries": deliveries,
    }


# ---------------------------------------------------------
# 5. CHRONOLOGICAL BUSINESS ACTIVITY
# ---------------------------------------------------------

def get_business_activity(start_utc, end_utc):
    """
    Create a chronological timeline of business activities.

    Sales come from Sale and SaleItem.
    Deliveries come from Delivery.
    Adjustments come from StockMovement.

    This avoids counting sales and deliveries twice.
    """

    _validate_period(start_utc, end_utc)

    generated_at = _utc_now()
    activities = []

    # A. SALES AND THEIR PRODUCTS

    sales = (
        Sale.query
        .filter(
            Sale.created_at >= start_utc,
            Sale.created_at < end_utc
        )
        .order_by(Sale.created_at.asc())
        .all()
    )

    sale_ids = [sale.id for sale in sales]

    sale_items_by_sale = {}

    if sale_ids:
        sale_item_rows = (
            db.session.query(SaleItem, Product)
            .join(Batch, Batch.id == SaleItem.batch_id)
            .join(Product, Product.id == Batch.product_id)
            .filter(SaleItem.sale_id.in_(sale_ids))
            .all()
        )

        for item, product in sale_item_rows:
            item_base_quantity = _get_base_quantity(item, product)

            sale_items_by_sale.setdefault(item.sale_id, []).append({
                "product_id": product.id,
                "product_name": _product_name(product),
                "product_code": product.code,
                "quantity_sold": _decimal_string(item.quantity),
                "selling_unit": item.unit_name,
                "base_quantity_sold": (
                    None
                    if item_base_quantity is None
                    else _decimal_string(item_base_quantity)
                ),
                "base_unit": product.unit,
                "subtotal": _decimal_string(item.subtotal),
            })

    for sale in sales:
        activities.append({
            "activity_type": "sale",
            "reference": sale.sale_code,
            "description": f"Sale recorded by {sale.attendant_name}",
            "amount": _decimal_string(sale.total_amount),
            "payment_method": sale.payment_method,
            "items": sale_items_by_sale.get(sale.id, []),
            "timestamp_utc": _format_datetime(sale.created_at),
            "timestamp_nairobi": _format_nairobi_datetime(
                sale.created_at
            ),
            "_sort_timestamp": sale.created_at,
        })

    # B. DELIVERIES AND THEIR PRODUCTS

    deliveries = (
        db.session.query(Delivery, Product)
        .join(Batch, Batch.id == Delivery.batch_id)
        .join(Product, Product.id == Batch.product_id)
        .filter(
            Delivery.received_at >= start_utc,
            Delivery.received_at < end_utc
        )
        .order_by(Delivery.received_at.asc())
        .all()
    )

    for delivery, product in deliveries:
        activities.append({
            "activity_type": "delivery",
            "reference": delivery.delivery_code,
            "description": (
                f"{_product_name(product)} received from "
                f"{delivery.supplier or 'Unknown supplier'}"
            ),
            "product_name": _product_name(product),
            "product_code": product.code,
            "supplier": delivery.supplier,
            "quantity_received": _decimal_string(
                delivery.quantity_received
            ),
            "received_unit": delivery.unit_name,
            "base_quantity_received": _decimal_string(
                delivery.quantity
            ),
            "base_unit": product.unit,
            "total_cost": _decimal_string(delivery.total_cost),
            "timestamp_utc": _format_datetime(delivery.received_at),
            "timestamp_nairobi": _format_nairobi_datetime(
                delivery.received_at
            ),
            "_sort_timestamp": delivery.received_at,
        })

    # C. STOCK ADJUSTMENTS

    adjustments = (
        db.session.query(StockMovement, Product)
        .join(Batch, Batch.id == StockMovement.batch_id)
        .join(Product, Product.id == Batch.product_id)
        .filter(
            StockMovement.movement_type == "adjustment",
            StockMovement.created_at >= start_utc,
            StockMovement.created_at < end_utc
        )
        .order_by(StockMovement.created_at.asc())
        .all()
    )

    for movement, product in adjustments:
        activities.append({
            "activity_type": "stock_adjustment",
            "reference": f"MOV-{movement.id}",
            "description": (
                f"{_product_name(product)}: "
                f"{movement.reason or 'Stock adjusted'}"
            ),
            "product_name": _product_name(product),
            "product_code": product.code,
            "quantity_change": _decimal_string(
                movement.quantity_delta
            ),
            "base_unit": product.unit,
            "reason": movement.reason,
            "timestamp_utc": _format_datetime(movement.created_at),
            "timestamp_nairobi": _format_nairobi_datetime(
                movement.created_at
            ),
            "_sort_timestamp": movement.created_at,
        })

    # D. SORT ALL ACTIVITIES CHRONOLOGICALLY

    activities.sort(key=lambda item: item["_sort_timestamp"])

    for activity in activities:
        activity.pop("_sort_timestamp")

    return {
        "report_type": "business_activity",
        "period": {
            "start_utc": _format_datetime(start_utc),
            "end_utc_exclusive": _format_datetime(end_utc),
        },
        "generated_at_utc": _format_datetime(generated_at),
        "generated_at_nairobi": _format_nairobi_datetime(generated_at),
        "total_activities": len(activities),
        "activities": activities,
    }


# ---------------------------------------------------------
# 6. STOCK RECONCILIATION
# ---------------------------------------------------------

def get_stock_reconciliation(start_utc, end_utc):
    """
    Reconcile expected stock against the actual stock ledger.

    Expected closing stock =
        Opening stock
        + Deliveries
        - Sales
        + Adjustments

    All quantities are calculated in each product's base unit.

    Reconciliation totals are grouped by base unit so that
    incompatible units are never added together.

    This function does not modify stock or database records.
    """

    _validate_period(start_utc, end_utc)

    generated_at = _utc_now()

    products = Product.query.order_by(
        Product.brand,
        Product.name
    ).all()

    balances = {}

    for product in products:
        balances[product.id] = {
            "product_id": product.id,
            "product_code": product.code,
            "product_name": _product_name(product),
            "base_unit": product.unit,
            "opening_stock": Decimal("0"),
            "deliveries_received": Decimal("0"),
            "sales_quantity": Decimal("0"),
            "adjustments": Decimal("0"),
            "actual_closing_stock": Decimal("0"),
            "unknown_sales_items": 0,
        }

    # A. OPENING STOCK

    opening_rows = (
        db.session.query(
            Batch.product_id,
            func.sum(StockMovement.quantity_delta)
        )
        .join(StockMovement, StockMovement.batch_id == Batch.id)
        .filter(StockMovement.created_at < start_utc)
        .group_by(Batch.product_id)
        .all()
    )

    for product_id, quantity in opening_rows:
        if product_id in balances:
            balances[product_id]["opening_stock"] = _decimal(quantity)

    # B. DELIVERIES DURING THE PERIOD

    delivery_rows = (
        db.session.query(
            Batch.product_id,
            func.sum(Delivery.quantity)
        )
        .join(Delivery, Delivery.batch_id == Batch.id)
        .filter(
            Delivery.received_at >= start_utc,
            Delivery.received_at < end_utc
        )
        .group_by(Batch.product_id)
        .all()
    )

    for product_id, quantity in delivery_rows:
        if product_id in balances:
            balances[product_id]["deliveries_received"] = _decimal(
                quantity
            )

    # C. SALES DURING THE PERIOD

    sale_items = (
        db.session.query(SaleItem, Product)
        .join(Batch, Batch.id == SaleItem.batch_id)
        .join(Product, Product.id == Batch.product_id)
        .join(Sale, Sale.id == SaleItem.sale_id)
        .filter(
            Sale.created_at >= start_utc,
            Sale.created_at < end_utc
        )
        .all()
    )

    for item, product in sale_items:
        if product.id not in balances:
            continue

        sold_quantity = _get_base_quantity(item, product)

        if sold_quantity is None:
            balances[product.id]["unknown_sales_items"] += 1
            continue

        balances[product.id]["sales_quantity"] += sold_quantity

    # D. ADJUSTMENTS DURING THE PERIOD

    adjustment_rows = (
        db.session.query(
            Batch.product_id,
            func.sum(StockMovement.quantity_delta)
        )
        .join(StockMovement, StockMovement.batch_id == Batch.id)
        .filter(
            StockMovement.movement_type == "adjustment",
            StockMovement.created_at >= start_utc,
            StockMovement.created_at < end_utc
        )
        .group_by(Batch.product_id)
        .all()
    )

    for product_id, quantity in adjustment_rows:
        if product_id in balances:
            balances[product_id]["adjustments"] = _decimal(quantity)

    # E. HISTORICAL CLOSING STOCK

    closing_rows = (
        db.session.query(
            Batch.product_id,
            func.sum(StockMovement.quantity_delta)
        )
        .join(StockMovement, StockMovement.batch_id == Batch.id)
        .filter(StockMovement.created_at < end_utc)
        .group_by(Batch.product_id)
        .all()
    )

    for product_id, quantity in closing_rows:
        if product_id in balances:
            balances[product_id]["actual_closing_stock"] = _decimal(
                quantity
            )

    # F. CALCULATE PRODUCT-LEVEL RECONCILIATION

    reconciliation = []

    complete_products = 0
    incomplete_products = 0
    reconciled_products = 0
    discrepant_products = 0

    unit_totals = {}

    for product_id, data in balances.items():

        expected_closing = (
            data["opening_stock"]
            + data["deliveries_received"]
            - data["sales_quantity"]
            + data["adjustments"]
        )

        unknown_count = data["unknown_sales_items"]

        if unknown_count == 0:
            difference = (
                expected_closing - data["actual_closing_stock"]
            )

            status = (
                "reconciled"
                if difference == 0
                else "discrepancy"
            )

            complete_products += 1

            if difference == 0:
                reconciled_products += 1
            else:
                discrepant_products += 1

        else:
            difference = None
            status = "incomplete"
            incomplete_products += 1

        reconciliation.append({
            "product_id": data["product_id"],
            "product_code": data["product_code"],
            "product_name": data["product_name"],
            "base_unit": data["base_unit"],

            "opening_stock": _decimal_string(
                data["opening_stock"]
            ),

            "deliveries_received": _decimal_string(
                data["deliveries_received"]
            ),

            "sales_quantity": _decimal_string(
                data["sales_quantity"]
            ),

            "adjustments": _decimal_string(
                data["adjustments"]
            ),

            "expected_closing_stock": _decimal_string(
                expected_closing
            ),

            "actual_closing_stock": _decimal_string(
                data["actual_closing_stock"]
            ),

            "difference": (
                None
                if difference is None
                else _decimal_string(difference)
            ),

            "unknown_sales_items": unknown_count,
            "status": status,
        })

        # G. GROUP TOTALS BY BASE UNIT

        unit = data["base_unit"] or "unspecified"

        if unit not in unit_totals:
            unit_totals[unit] = {
                "base_unit": unit,
                "product_count": 0,
                "complete_products": 0,
                "incomplete_products": 0,
                "opening_stock": Decimal("0"),
                "deliveries_received": Decimal("0"),
                "known_sales_quantity": Decimal("0"),
                "adjustments": Decimal("0"),
                "actual_closing_stock": Decimal("0"),
                "unknown_sales_items": 0,
            }

        totals = unit_totals[unit]

        totals["product_count"] += 1
        totals["opening_stock"] += data["opening_stock"]
        totals["deliveries_received"] += data["deliveries_received"]
        totals["known_sales_quantity"] += data["sales_quantity"]
        totals["adjustments"] += data["adjustments"]
        totals["actual_closing_stock"] += data["actual_closing_stock"]
        totals["unknown_sales_items"] += unknown_count

        if unknown_count:
            totals["incomplete_products"] += 1
        else:
            totals["complete_products"] += 1

    # H. FINALIZE BASE-UNIT TOTALS

    totals_by_base_unit = {}

    for unit, totals in unit_totals.items():

        is_complete = totals["incomplete_products"] == 0

        expected_closing = (
            totals["opening_stock"]
            + totals["deliveries_received"]
            - totals["known_sales_quantity"]
            + totals["adjustments"]
        )

        difference = (
            expected_closing - totals["actual_closing_stock"]
        )

        totals_by_base_unit[unit] = {
            "base_unit": unit,
            "product_count": totals["product_count"],
            "complete_products": totals["complete_products"],
            "incomplete_products": totals["incomplete_products"],

            "opening_stock": _decimal_string(
                totals["opening_stock"]
            ),

            "deliveries_received": _decimal_string(
                totals["deliveries_received"]
            ),

            "known_sales_quantity": _decimal_string(
                totals["known_sales_quantity"]
            ),

            "sales_quantity": (
                _decimal_string(totals["known_sales_quantity"])
                if is_complete
                else None
            ),

            "adjustments": _decimal_string(
                totals["adjustments"]
            ),

            "expected_closing_stock": (
                _decimal_string(expected_closing)
                if is_complete
                else None
            ),

            "actual_closing_stock": _decimal_string(
                totals["actual_closing_stock"]
            ),

            "difference": (
                _decimal_string(difference)
                if is_complete
                else None
            ),

            "unknown_sales_items": totals["unknown_sales_items"],

            "status": (
                "complete"
                if is_complete
                else "incomplete"
            ),
        }

    # I. OVERALL RECONCILIATION STATUS

    if incomplete_products:
        overall_status = "incomplete"
    elif discrepant_products:
        overall_status = "discrepancy"
    else:
        overall_status = "reconciled"

    return {
        "report_type": "stock_reconciliation",
        "stock_position": "historical_closing_at_period_end",

        "period": {
            "start_utc": _format_datetime(start_utc),
            "end_utc_exclusive": _format_datetime(end_utc),
        },

        "generated_at_utc": _format_datetime(generated_at),
        "generated_at_nairobi": _format_nairobi_datetime(generated_at),

        "overall_status": overall_status,

        "summary": {
            "total_products": len(reconciliation),
            "complete_products": complete_products,
            "incomplete_products": incomplete_products,
            "reconciled_products": reconciled_products,
            "discrepant_products": discrepant_products,
        },

        "totals_by_base_unit": totals_by_base_unit,

        "products": reconciliation,

        "explanation": (
            "Expected stock is calculated from opening stock, "
            "deliveries, sales and adjustments. Actual stock is "
            "calculated independently from the stock movement ledger "
            "at the historical reporting period end. Reconciliation "
            "totals are grouped by base unit, so incompatible units "
            "are never added together. A difference of zero means "
            "the two calculations agree. Incomplete means at least "
            "one sale has no reliable base-unit quantity. This "
            "historical closing stock is not the same as current stock."
        ),
    }
