
import os

from flask import (
    Flask,
    render_template,
    request,
    redirect,
    url_for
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
    # RECORD SALE / POS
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

            product_code = request.form.get(
                "product_code", ""
            ).strip().upper()

            quantity = request.form.get(
                "quantity", ""
            ).strip()

            unit_name = request.form.get(
                "unit_name", ""
            ).strip()

            attendant_name = request.form.get(
                "attendant_name", ""
            ).strip()

            payment_method = request.form.get(
                "payment_method", ""
            ).strip()

            try:
                result = record_sale(
                    product_code=product_code,
                    quantity=quantity,
                    unit_name=unit_name,
                    attendant_name=attendant_name,
                    payment_method=payment_method
                )

                return render_template(
                    "sales/create.html",
                    products=products,
                    units=units,
                    result=result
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

    return app


app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
