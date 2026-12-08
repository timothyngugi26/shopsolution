
import uuid
from decimal import Decimal

from extensions import db
from models import Product, ProductUnit, Batch, Delivery, StockMovement


def receive_stock(
    product_code,
    quantity_received,
    unit_name,
    unit_cost,
    supplier
):
    try:
        # 1. Find the product
        product = Product.query.filter_by(
            code=product_code
        ).first()

        if not product:
            raise ValueError("Product not found.")

        # 2. Find the registered receiving unit
        product_unit = ProductUnit.query.filter_by(
            product_id=product.id,
            unit_name=unit_name
        ).first()

        if not product_unit:
            raise ValueError("Product unit not found.")

        # 3. Find the existing batch
        batch = Batch.query.filter_by(
            product_id=product.id
        ).first()

        if not batch:
            raise ValueError("Product batch not found.")

        # 4. Convert input values into Decimal
        quantity_received = Decimal(str(quantity_received))
        conversion_factor = Decimal(
            str(product_unit.conversion_factor)
        )
        unit_cost = Decimal(str(unit_cost))

        # 5. Validate the transaction
        if quantity_received <= 0:
            raise ValueError("Quantity must be greater than zero.")

        if unit_cost < 0:
            raise ValueError("Unit cost cannot be negative.")

        if conversion_factor <= 0:
            raise ValueError("Conversion factor must be positive.")

        if not supplier or not supplier.strip():
            raise ValueError("Supplier name is required.")

        # 6. Calculate base quantity and total purchase cost
        base_quantity = quantity_received * conversion_factor

        total_cost = quantity_received * unit_cost

        # 7. Create delivery record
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

        # 8. Flush to obtain the delivery ID
        # This does not permanently commit the transaction.
        db.session.flush()

        # 9. Create stock movement
        movement = StockMovement(
            batch_id=batch.id,
            delivery_id=delivery.id,
            movement_type="delivery",
            quantity_delta=base_quantity,
            reason=f"Stock received from {supplier.strip()}"
        )

        db.session.add(movement)

        # 10. Commit both records together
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
        # If anything fails, cancel all pending database changes.
        db.session.rollback()
        raise
