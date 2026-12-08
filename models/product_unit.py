
from extensions import db


class ProductUnit(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    product_id = db.Column(
        db.Integer,
        db.ForeignKey("product.id"),
        nullable=False
    )

    unit_name = db.Column(
        db.String(30),
        nullable=False
    )

    conversion_factor = db.Column(
        db.Numeric(12, 3),
        nullable=False
    )

    selling_price = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    is_base_unit = db.Column(
        db.Boolean,
        default=False
    )

    __table_args__ = (
        db.UniqueConstraint(
            "product_id",
            "unit_name",
            name="unique_product_unit"
        ),
    )

    def __repr__(self):
        return f"<ProductUnit {self.unit_name}>"
