
from extensions import db


class SaleItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    sale_id = db.Column(
        db.Integer,
        db.ForeignKey("sale.id"),
        nullable=False
    )

    batch_id = db.Column(
        db.Integer,
        db.ForeignKey("batch.id"),
        nullable=False
    )

    # The registered unit the customer purchased.
    # Nullable so existing historical records remain valid.
    product_unit_id = db.Column(
        db.Integer,
        db.ForeignKey("product_unit.id"),
        nullable=True
    )

    # Snapshot of the unit name at the time of sale.
    unit_name = db.Column(
        db.String(30),
        nullable=True
    )

    # Number of selling units purchased.
    quantity = db.Column(
        db.Numeric(12, 3),
        nullable=False
    )

    # How many base units one selling unit represents.
    conversion_factor = db.Column(
        db.Numeric(12, 3),
        nullable=True
    )

    # Actual quantity removed from inventory.
    base_quantity = db.Column(
        db.Numeric(12, 3),
        nullable=True
    )

    # Price per selling unit at the time of sale.
    unit_price = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    subtotal = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    def __repr__(self):
        return f"<SaleItem {self.id}>"
