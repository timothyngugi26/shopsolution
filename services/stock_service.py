
import uuid
from decimal import Decimal

from extensions import db
from models import (
    Product,
    ProductUnit,
    Batch,
    Delivery,
    StockMovement
)


def receive_stock(
    product_code,
    quantity_received,
    unit_name,
    unit_cost,
    supplier
):
    try:
        product = Product.query.filter_by(
            code=product_code
        ).first()

        if not product:
            raise ValueError("Product not found.")

        product_unit = ProductUnit.query.filter_by(
            product_id=product.id,
            unit_name=unit_name
        ).first()

        if not product_unit:
            raise ValueError("Product unit not found.")

        batch = Batch.query.filter_by(
            product_id=product.id
        ).first()

        if not batch:
            raise ValueError("Product batch not found.")

        quantity_received = Decimal(str(quantity_received))
        conversion_factor = Decimal(
            str(product_unit.conversion_factor)
        )
        unit_cost = Decimal(str(unit_cost))

        if quantity_received <= 0:
            raise ValueError("Quantity must be greater than zero.")

        if unit_cost < 0:
            raise ValueError("Unit cost cannot be negative.")

        if conversion_factor <= 0:
            raise ValueError("Conversion factor must be positive.")

        if not supplier or not supplier.strip():
            raise ValueError("Supplier name is required.")

        base_quantity = quantity_received * conversion_factor
        total_cost = quantity_received * unit_cost

        delivery = Delivery(
            delivery_code=f"DEL-{uuid.uuid4().hex[:10].upper()}",
            batch_id=batch.id,
            quantity_received=quantity_received,
            unit_name=product_unit.unit_name,
            conversion_factor=conversion_factor,
            quantity=base_quantity,
            unit_cost=unit_cost,
            total_cost=total_cost,
            supplier=supplier.strip()
        )

        db.session.add(delivery)
        db.session.flush()

        movement = StockMovement(
            batch_id=batch.id,
            delivery_id=delivery.id,
            movement_type="delivery",
            quantity_delta=base_quantity,
            reason=f"Stock received from {supplier.strip()}"
        )

        db.session.add(movement)
        db.session.commit()

        return {
            "success": True,
            "delivery_code": delivery.delivery_code,
            "product": product.display_name,
            "quantity_received": quantity_received,
            "unit_name": product_unit.unit_name,
            "base_quantity": base_quantity,
            "base_unit": product.unit,
            "unit_cost": unit_cost,
            "total_cost": total_cost,
            "supplier": supplier.strip()
        }

    except Exception:
        db.session.rollback()
        raise


def adjust_stock(
    product_code,
    quantity,
    direction,
    adjustment_type,
    reason
):
    try:
        # Find the product.
        product = Product.query.filter_by(
            code=product_code
        ).first()

        if not product:
            raise ValueError("Product not found.")

        # Find its batch.
        batch = Batch.query.filter_by(
            product_id=product.id
        ).first()

        if not batch:
            raise ValueError("Product batch not found.")

        quantity = Decimal(str(quantity))

        # Validate the quantity.
        if quantity <= 0:
            raise ValueError(
                "Adjustment quantity must be greater than zero."
            )

        # Validate the adjustment direction.
        if direction not in ("increase", "decrease"):
            raise ValueError(
                "Direction must be increase or decrease."
            )

        # Validate the adjustment category.
        allowed_types = (
            "damage",
            "expiry",
            "loss",
            "stock_count",
            "other"
        )

        if adjustment_type not in allowed_types:
            raise ValueError("Invalid adjustment type.")

        if not reason or not reason.strip():
            raise ValueError("Please provide a reason.")

        # Calculate current stock from the movement ledger.
        current_stock = db.session.query(
            db.func.coalesce(
                db.func.sum(StockMovement.quantity_delta),
                0
            )
        ).filter_by(
            batch_id=batch.id
        ).scalar()

        current_stock = Decimal(str(current_stock))

        # Decide whether to add or subtract stock.
        if direction == "increase":
            quantity_delta = quantity

        else:
            quantity_delta = -quantity

            if current_stock < quantity:
                raise ValueError(
                    f"Insufficient stock. Available stock is "
                    f"{current_stock} {product.unit}."
                )

        new_stock = current_stock + quantity_delta

        # Record the adjustment in the stock ledger.
        movement = StockMovement(
            batch_id=batch.id,
            delivery_id=None,
            movement_type="adjustment",
            quantity_delta=quantity_delta,
            reason=(
                f"{adjustment_type.replace('_', ' ').title()}: "
                f"{reason.strip()}"
            )
        )

        db.session.add(movement)

        # Save the adjustment.
        db.session.commit()

        return {
            "success": True,
            "product": product.display_name,
            "product_code": product.code,
            "adjustment_type": adjustment_type,
            "direction": direction,
            "quantity_adjusted": quantity,
            "quantity_delta": quantity_delta,
            "previous_stock": current_stock,
            "new_stock": new_stock,
            "base_unit": product.unit,
            "reason": reason.strip()
        }

    except Exception:
        db.session.rollback()
        raise
