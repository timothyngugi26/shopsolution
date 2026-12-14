
import os

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for,
    abort,
    jsonify
)

from sqlalchemy import func

from config import Config
from extensions import db, migrate


def create_app():

    app = Flask(__name__)

    app.config.from_object(Config)

    os.makedirs(
        os.path.join(app.root_path, "instance"),
        exist_ok=True
    )

    db.init_app(app)
    migrate.init_app(app, db)

    from models import (
        Product,
        Batch,
        Delivery,
        StockMovement,
        Sale,
        SaleItem,
        ProductUnit
    )

    with app.app_context():
        db.create_all()

    # --------------------------------
    # HOME ROUTE
    # --------------------------------

    @app.route("/")
    def home():
        return redirect(url_for("dashboard"))

    # --------------------------------
    # DASHBOARD ROUTE
    # --------------------------------

    @app.route("/dashboard")
    def dashboard():

        inventory = (
            db.session.query(
                Product,
                func.coalesce(
                    func.sum(StockMovement.quantity_delta),
                    0
                ).label("stock_balance")
            )
            .outerjoin(
                Batch,
                Product.id == Batch.product_id
            )
            .outerjoin(
                StockMovement,
                Batch.id == StockMovement.batch_id
            )
            .group_by(Product.id)
            .order_by(Product.brand, Product.name)
            .all()
        )

        total_products = Product.query.count()

        return render_template(
            "dashboard.html",
            inventory=inventory,
            total_products=total_products
        )

    # --------------------------------
    # SHOPSTOCK AI PAGE
    # --------------------------------

    @app.route("/ai-assistant")
    def ai_assistant_page():

        return render_template(
            "ai/assistant.html"
        )

    # --------------------------------
    # SHOPSTOCK AI QUESTION ENDPOINT
    # --------------------------------

    @app.route("/ai-assistant/ask", methods=["POST"])
    def ai_assistant_ask():

        data = request.get_json(silent=True) or {}

        question = data.get("question", "")

        if not isinstance(question, str) or not question.strip():

            return jsonify({
                "success": False,
                "error": "Please enter a question."
            }), 400

        question = question.strip()

        if len(question) > 2000:

            return jsonify({
                "success": False,
                "error": "Your question is too long. "
                         "Please keep it below 2,000 characters."
            }), 400

        try:

            from ai.assistant import ask_shopstock_ai

            result = ask_shopstock_ai(question)

            return jsonify({
                "success": True,
                "answer": result["answer"],
                "model": result["model"],
                "reporting_period": result["reporting_period"],
                "reporting_timezone": result["reporting_timezone"],
                "reports_used": result["reports_used"]
            })

        except ValueError as error:

            return jsonify({
                "success": False,
                "error": str(error)
            }), 400

        except Exception:

            app.logger.exception(
                "ShopStock AI request failed."
            )

            return jsonify({
                "success": False,
                "error": (
                    "ShopStock AI could not process your question. "
                    "Please try again."
                )
            }), 500

    # --------------------------------
    # PRODUCT REGISTRATION
    # --------------------------------

    @app.route("/products/register", methods=["GET", "POST"])
    def register_product():

        if request.method == "POST":

            code = request.form.get(
                "code", ""
            ).strip().upper()

            brand = request.form.get(
                "brand", ""
            ).strip()

            name = request.form.get(
                "name", ""
            ).strip()

            unit = request.form.get(
                "unit", ""
            ).strip()

            if not all([code, brand, name, unit]):
                return render_template(
                    "products/register.html",
                    error="Please fill in all fields."
                )

            existing_product = Product.query.filter_by(
                code=code
            ).first()

            if existing_product:
                return render_template(
                    "products/register.html",
                    error="This product code already exists."
                )

            product = Product(
                code=code,
                brand=brand,
                name=name,
                unit=unit
            )

            try:
                db.session.add(product)
                db.session.flush()

                base_unit = ProductUnit(
                    product_id=product.id,
                    unit_name=unit,
                    conversion_factor=1,
                    selling_price=0,
                    is_base_unit=True
                )

                db.session.add(base_unit)

                batch = Batch(
                    batch_code=f"{code}-BATCH",
                    product_id=product.id
                )

                db.session.add(batch)
                db.session.commit()

            except Exception:
                db.session.rollback()
                raise

            return redirect(
                url_for("register_product", success=1)
            )

        return render_template(
            "products/register.html",
            success=request.args.get("success")
        )

    # --------------------------------
    # PRODUCT UNITS AND PRICING
    # --------------------------------

    @app.route("/products/units", methods=["GET", "POST"])
    def manage_product_units():

        products = Product.query.order_by(
            Product.brand,
            Product.name
        ).all()

        if request.method == "POST":

            product_id = request.form.get("product_id", "")

            unit_name = request.form.get(
                "unit_name", ""
            ).strip().lower()

            conversion_input = request.form.get(
                "conversion_factor", ""
            ).strip()

            price_input = request.form.get(
                "selling_price", ""
            ).strip()

            if not all([
                product_id,
                unit_name,
                conversion_input,
                price_input
            ]):
                return render_template(
                    "products/units.html",
                    products=products,
                    error="Please fill in all fields."
                )

            product = db.session.get(Product, product_id)

            if not product:
                return render_template(
                    "products/units.html",
                    products=products,
                    error="Selected product was not found."
                )

            from decimal import Decimal, InvalidOperation

            try:
                conversion_factor = Decimal(conversion_input)
                selling_price = Decimal(price_input)

            except InvalidOperation:
                return render_template(
                    "products/units.html",
                    products=products,
                    error="Enter valid numbers for conversion and price."
                )

            if (
                not conversion_factor.is_finite()
                or not selling_price.is_finite()
            ):
                return render_template(
                    "products/units.html",
                    products=products,
                    error="Enter valid numeric values."
                )

            if conversion_factor <= 0:
                return render_template(
                    "products/units.html",
                    products=products,
                    error="Conversion factor must be greater than zero."
                )

            if selling_price < 0:
                return render_template(
                    "products/units.html",
                    products=products,
                    error="Selling price cannot be negative."
                )

            existing_unit = ProductUnit.query.filter(
                ProductUnit.product_id == product.id,
                func.lower(ProductUnit.unit_name) == unit_name
            ).first()

            if existing_unit:
                return render_template(
                    "products/units.html",
                    products=products,
                    error="This unit already exists for this product."
                )

            new_unit = ProductUnit(
                product_id=product.id,
                unit_name=unit_name,
                conversion_factor=conversion_factor,
                selling_price=selling_price,
                is_base_unit=False
            )

            try:
                db.session.add(new_unit)
                db.session.commit()

            except Exception:
                db.session.rollback()
                raise

            return redirect(
                url_for("manage_product_units", success=1)
            )

        return render_template(
            "products/units.html",
            products=products,
            success=request.args.get("success")
        )

    # --------------------------------
    # RECEIVE STOCK
    # --------------------------------

    @app.route("/stock/receive", methods=["GET", "POST"])
    def receive_stock_page():

        from services.stock_service import receive_stock

        products = Product.query.order_by(
            Product.brand,
            Product.name
        ).all()

        units = ProductUnit.query.order_by(
            ProductUnit.product_id,
            ProductUnit.unit_name
        ).all()

        if request.method == "POST":

            product_code = request.form.get(
                "product_code", ""
            ).strip().upper()

            quantity_received = request.form.get(
                "quantity_received", ""
            ).strip()

            unit_name = request.form.get(
                "unit_name", ""
            ).strip()

            unit_cost = request.form.get(
                "unit_cost", ""
            ).strip()

            supplier = request.form.get(
                "supplier", ""
            ).strip()

            try:

                result = receive_stock(
                    product_code=product_code,
                    quantity_received=quantity_received,
                    unit_name=unit_name,
                    unit_cost=unit_cost,
                    supplier=supplier
                )

                return render_template(
                    "stock/receive.html",
                    products=products,
                    units=units,
                    result=result
                )

            except Exception as error:

                return render_template(
                    "stock/receive.html",
                    products=products,
                    units=units,
                    error=str(error)
                )

        return render_template(
            "stock/receive.html",
            products=products,
            units=units
        )

    # --------------------------------
    # STOCK ADJUSTMENTS
    # --------------------------------

    @app.route("/stock/adjust", methods=["GET", "POST"])
    def adjust_stock_page():

        from services.stock_service import adjust_stock

        products = Product.query.order_by(
            Product.brand,
            Product.name
        ).all()

        if request.method == "POST":

            product_code = request.form.get(
                "product_code", ""
            ).strip().upper()

            quantity = request.form.get(
                "quantity", ""
            ).strip()

            direction = request.form.get(
                "direction", ""
            ).strip()

            adjustment_type = request.form.get(
                "adjustment_type", ""
            ).strip()

            reason = request.form.get(
                "reason", ""
            ).strip()

            try:

                result = adjust_stock(
                    product_code=product_code,
                    quantity=quantity,
                    direction=direction,
                    adjustment_type=adjustment_type,
                    reason=reason
                )

                return render_template(
                    "stock/adjust.html",
                    products=products,
                    result=result
                )

            except Exception as error:

                return render_template(
                    "stock/adjust.html",
                    products=products,
                    error=str(error)
                )

        return render_template(
            "stock/adjust.html",
            products=products
        )

    # --------------------------------
    # RECORD SALE / MULTI-PRODUCT POS
    # --------------------------------

    @app.route("/sales/create", methods=["GET", "POST"])
    def create_sale():

        from services.sales_service import record_sale

        products = Product.query.order_by(
            Product.brand,
            Product.name
        ).all()

        units = ProductUnit.query.order_by(
            ProductUnit.product_id,
            ProductUnit.unit_name
        ).all()

        if request.method == "POST":

            import json

            cart_data = request.form.get(
                "cart_items", ""
            )

            attendant_name = request.form.get(
                "attendant_name", ""
            ).strip()

            payment_method = request.form.get(
                "payment_method", ""
            ).strip()

            try:

                if not cart_data:
                    raise ValueError(
                        "Your shopping cart is empty."
                    )

                try:
                    cart_items = json.loads(cart_data)

                except (json.JSONDecodeError, TypeError):
                    raise ValueError(
                        "Invalid shopping cart data. "
                        "Please add your products again."
                    )

                result = record_sale(
                    cart_items=cart_items,
                    attendant_name=attendant_name,
                    payment_method=payment_method
                )

                return redirect(
                    url_for(
                        "sale_detail",
                        sale_id=Sale.query.filter_by(
                            sale_code=result["sale_code"]
                        ).first().id
                    )
                )

            except Exception as error:

                return render_template(
                    "sales/create.html",
                    products=products,
                    units=units,
                    error=str(error)
                )

        return render_template(
            "sales/create.html",
            products=products,
            units=units
        )

    # --------------------------------
    # SALES HISTORY
    # --------------------------------

    @app.route("/sales/history")
    def sales_history():

        sales = Sale.query.order_by(
            Sale.created_at.desc(),
            Sale.id.desc()
        ).all()

        return render_template(
            "sales/history.html",
            sales=sales
        )

    # --------------------------------
    # INDIVIDUAL SALE DETAILS / RECEIPT
    # --------------------------------

    @app.route("/sales/<int:sale_id>")
    def sale_detail(sale_id):

        sale = db.session.get(Sale, sale_id)

        if not sale:
            abort(404)

        items = (
            db.session.query(
                SaleItem,
                Batch,
                Product
            )
            .join(
                Batch,
                SaleItem.batch_id == Batch.id
            )
            .join(
                Product,
                Batch.product_id == Product.id
            )
            .filter(
                SaleItem.sale_id == sale.id
            )
            .all()
        )

        return render_template(
            "sales/detail.html",
            sale=sale,
            items=items
        )

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
