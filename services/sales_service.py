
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
    cart_items,
    attendant_name,
    payment_method
):
    """
    Record a sale containing multiple products.

    Each cart item must contain:
        product_code
        quantity
        unit_name

    All sale records and stock deductions are
    committed together as one database transaction.
    """

    try:

        # -----------------------------------------
        # 1. Validate the general sale information.
        # -----------------------------------------

        if not attendant_name or not attendant_name.strip():
            raise ValueError("Attendant name is required.")

        if not payment_method or not payment_method.strip():
            raise ValueError("Payment method is required.")

        if not isinstance(cart_items, list) or not cart_items:
            raise ValueError("Add at least one product to the cart.")

        attendant_name = attendant_name.strip()
        payment_method = payment_method.strip().lower()

        # -----------------------------------------
        # 2. Prepare the cart and stock calculations.
        # -----------------------------------------

        prepared_items = []

        stock_balances = {}
        required_stock = {}

        total_amount = Decimal("0.00")

        # -----------------------------------------
        # 3. Validate every product in the cart.
        # -----------------------------------------

        for index, cart_item in enumerate(cart_items, start=1):

            if not isinstance(cart_item, dict):
                raise ValueError(
                    f"Invalid information for cart item {index}."
                )

            product_code = str(
                cart_item.get("product_code", "")
            ).strip().upper()

            unit_name = str(
                cart_item.get("unit_name", "")
            ).strip()

            quantity_input = cart_item.get("quantity")

            if not product_code or not unit_name:
                raise ValueError(
                    f"Product and selling unit are required "
                    f"for cart item {index}."
                )

            # Find the product.

            product = Product.query.filter_by(
                code=product_code
            ).first()

            if not product:
                raise ValueError(
                    f"Product {product_code} was not found."
                )

            # Find its registered selling unit.

            product_unit = ProductUnit.query.filter_by(
                product_id=product.id,
                unit_name=unit_name
            ).first()

            if not product_unit:
                raise ValueError(
                    f"Selling unit '{unit_name}' was not found "
                    f"for {product.display_name}."
                )

            # Find its inventory batch.

            batch = Batch.query.filter_by(
                product_id=product.id
            ).first()

            if not batch:
                raise ValueError(
                    f"Product batch was not found for "
                    f"{product.display_name}."
                )

            # Convert numeric values safely.

            try:

                quantity = Decimal(str(quantity_input))

                conversion_factor = Decimal(
                    str(product_unit.conversion_factor)
                )

                unit_price = Decimal(
                    str(product_unit.selling_price)
                )

            except (
                InvalidOperation,
                TypeError,
                ValueError
            ):

                raise ValueError(
                    f"Enter valid quantity values for "
                    f"{product.display_name}."
                )

            # Validate quantity.

            if not quantity.is_finite() or quantity <= 0:
                raise ValueError(
                    f"Quantity for {product.display_name} "
                    f"must be greater than zero."
                )

            if (
                not conversion_factor.is_finite()
                or conversion_factor <= 0
            ):
                raise ValueError(
                    f"Invalid conversion factor for "
                    f"{product.display_name}."
                )

            if (
                not unit_price.is_finite()
                or unit_price <= 0
            ):
                raise ValueError(
                    f"{product.display_name} ({unit_name}) "
                    f"has no valid selling price. "
                    f"Update its price under Product Units."
                )

            # Calculate the quantities and amounts.

            base_quantity = quantity * conversion_factor

            subtotal = quantity * unit_price

            # Save the prepared item for later.

            prepared_items.append({
                "product": product,
                "product_unit": product_unit,
                "batch": batch,
                "quantity": quantity,
                "conversion_factor": conversion_factor,
                "base_quantity": base_quantity,
                "unit_price": unit_price,
                "subtotal": subtotal
            })

            # Add the amount to the overall cart total.

            total_amount += subtotal

            # -----------------------------------------
            # 4. Aggregate stock requirements.
            # -----------------------------------------

            # If the same product appears more than once,
            # its stock requirements must be added together.

            if batch.id not in required_stock:
                required_stock[batch.id] = Decimal("0")

            required_stock[batch.id] += base_quantity

            # Read the current stock balance once per batch.

            if batch.id not in stock_balances:

                stock_balance = db.session.query(
                    db.func.coalesce(
                        db.func.sum(
                            StockMovement.quantity_delta
                        ),
                        0
                    )
                ).filter(
                    StockMovement.batch_id == batch.id
                ).scalar()

                stock_balances[batch.id] = Decimal(
                    str(stock_balance)
                )

        # -----------------------------------------
        # 5. Check stock for every product.
        # -----------------------------------------

        # We check the entire cart before creating
        # the sale. One insufficient product blocks
        # the whole checkout.

        for item in prepared_items:

            batch = item["batch"]
            product = item["product"]

            available_stock = stock_balances[batch.id]

            total_required = required_stock[batch.id]

            if total_required > available_stock:

                raise ValueError(
                    f"Insufficient stock for {product.display_name}. "
                    f"Available: {available_stock} {product.unit}. "
                    f"Required: {total_required} {product.unit}."
                )

        # -----------------------------------------
        # 6. Create one sale header.
        # -----------------------------------------

        sale = Sale(
            sale_code=f"SALE-{uuid.uuid4().hex[:10].upper()}",
            attendant_name=attendant_name,
            payment_method=payment_method,
            total_amount=total_amount
        )

        db.session.add(sale)

        # Flush gives us the sale ID before committing.

        db.session.flush()

        # -----------------------------------------
        # 7. Create one SaleItem per cart item.
        # -----------------------------------------

        for item in prepared_items:

            product = item["product"]
            product_unit = item["product_unit"]
            batch = item["batch"]

            sale_item = SaleItem(
                sale_id=sale.id,
                batch_id=batch.id,
                product_unit_id=product_unit.id,
                unit_name=product_unit.unit_name,
                quantity=item["quantity"],
                conversion_factor=item["conversion_factor"],
                base_quantity=item["base_quantity"],
                unit_price=item["unit_price"],
                subtotal=item["subtotal"]
            )

            db.session.add(sale_item)

            # -----------------------------------------
            # 8. Record the stock deduction.
            # -----------------------------------------

            movement = StockMovement(
                batch_id=batch.id,
                movement_type="sale",
                quantity_delta=-item["base_quantity"],
                reason=f"Sale {sale.sale_code}"
            )

            db.session.add(movement)

        # -----------------------------------------
        # 9. Save the complete transaction.
        # -----------------------------------------

        db.session.commit()

        # -----------------------------------------
        # 10. Prepare the result for the POS screen.
        # -----------------------------------------

        result_items = []

        remaining_stock = {}

        for item in prepared_items:

            product = item["product"]
            batch = item["batch"]

            remaining = (
                stock_balances[batch.id]
                - required_stock[batch.id]
            )

            remaining_stock[batch.id] = remaining

            result_items.append({
                "product": product.display_name,
                "product_code": product.code,
                "quantity": item["quantity"],
                "unit_name": item["product_unit"].unit_name,
                "base_quantity": item["base_quantity"],
                "base_unit": product.unit,
                "unit_price": item["unit_price"],
                "subtotal": item["subtotal"],
                "remaining_stock": remaining
            })

        return {
            "success": True,
            "sale_code": sale.sale_code,
            "attendant_name": attendant_name,
            "payment_method": payment_method,
            "total_amount": total_amount,
            "items": result_items
        }

    except Exception:

        # If anything fails, undo all pending changes.

        db.session.rollback()

        raise
