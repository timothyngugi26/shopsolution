
import uuid
from decimal import Decimal, InvalidOperation

from extensions import db

from models import (
    Product,
    ProductUnit,
    Batch,
    Sale,
    SaleItem,
    StockMovement
)


def record_sale(
    product_code,
    quantity,
    unit_name,
    attendant_name,
    payment_method
):
    """
    Record one product sale and deduct the equivalent
    base quantity from inventory.
    """

    try:
        # 1. Find the product.
        product = Product.query.filter_by(
            code=product_code
        ).first()

        if not product:
            raise ValueError("Product not found.")

        # 2. Find the selected selling unit.
        product_unit = ProductUnit.query.filter_by(
            product_id=product.id,
            unit_name=unit_name
        ).first()

        if not product_unit:
            raise ValueError("Selected product unit was not found.")

        # 3. Find the product's batch.
        batch = Batch.query.filter_by(
            product_id=product.id
        ).first()

        if not batch:
            raise ValueError("Product batch was not found.")

        # 4. Convert input values into Decimal.
        try:
            quantity = Decimal(str(quantity))
            conversion_factor = Decimal(
                str(product_unit.conversion_factor)
            )
            unit_price = Decimal(
                str(product_unit.selling_price)
            )

        except (InvalidOperation, TypeError, ValueError):
            raise ValueError("Enter valid quantity and price values.")

        # 5. Validate the sale.
        if not quantity.is_finite() or quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")

        if not conversion_factor.is_finite() or conversion_factor <= 0:
            raise ValueError("Invalid product conversion factor.")

        if not unit_price.is_finite() or unit_price <= 0:
            raise ValueError(
                "This product unit has no valid selling price. "
                "Set its selling price under Product Units first."
            )

        if not attendant_name or not attendant_name.strip():
            raise ValueError("Attendant name is required.")

        if not payment_method or not payment_method.strip():
            raise ValueError("Payment method is required.")

        # 6. Convert selling quantity into base quantity.
        base_quantity = quantity * conversion_factor

        # 7. Calculate the sale amount.
        subtotal = quantity * unit_price

        # 8. Calculate available stock from the movement ledger.
        stock_balance = db.session.query(
            db.func.coalesce(
                db.func.sum(StockMovement.quantity_delta),
                0
            )
        ).filter(
            StockMovement.batch_id == batch.id
        ).scalar()

        stock_balance = Decimal(str(stock_balance))

        # 9. Prevent selling more stock than is available.
        if base_quantity > stock_balance:
            raise ValueError(
                f"Insufficient stock. Available: "
                f"{stock_balance} {product.unit}. "
                f"Required: {base_quantity} {product.unit}."
            )

        # 10. Create the sale header.
        sale = Sale(
            sale_code=f"SALE-{uuid.uuid4().hex[:10].upper()}",
            attendant_name=attendant_name.strip(),
            payment_method=payment_method.strip().lower(),
            total_amount=subtotal
        )

        db.session.add(sale)
        db.session.flush()

        # 11. Create the sale item.
        sale_item = SaleItem(
            sale_id=sale.id,
            batch_id=batch.id,
            product_unit_id=product_unit.id,
            unit_name=product_unit.unit_name,
            quantity=quantity,
            conversion_factor=conversion_factor,
            base_quantity=base_quantity,
            unit_price=unit_price,
            subtotal=subtotal
        )

        db.session.add(sale_item)

        # 12. Record the stock deduction.
        movement = StockMovement(
            batch_id=batch.id,
            movement_type="sale",
            quantity_delta=-base_quantity,
            reason=f"Sale {sale.sale_code}"
        )

        db.session.add(movement)

        # 13. Save everything together.
        db.session.commit()

        return {
            "success": True,
            "sale_code": sale.sale_code,
            "product": product.display_name,
            "quantity": quantity,
            "unit_name": product_unit.unit_name,
            "base_quantity": base_quantity,
            "base_unit": product.unit,
            "unit_price": unit_price,
            "subtotal": subtotal,
            "payment_method": sale.payment_method,
            "attendant_name": sale.attendant_name,
            "remaining_stock": stock_balance - base_quantity
        }

    except Exception:
        db.session.rollback()
        raise
