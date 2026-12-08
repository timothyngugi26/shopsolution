
from datetime import datetime
from extensions import db


class Delivery(db.Model):

    id = db.Column(
        db.Integer,
        primary_key=True
    )

    delivery_code = db.Column(
        db.String(30),
        unique=True,
        nullable=False
    )

    batch_id = db.Column(
        db.Integer,
        db.ForeignKey("batch.id"),
        nullable=False
    )

    # Quantity as received from the supplier
    quantity_received = db.Column(
        db.Numeric(12, 3),
        nullable=False
    )

    # Unit used by the supplier: carton, packet, piece, etc.
    unit_name = db.Column(
        db.String(30),
        nullable=False
    )

    # Number of base units contained in one received unit
    conversion_factor = db.Column(
        db.Numeric(12, 3),
        nullable=False
    )

    # Quantity converted into the product's base unit
    quantity = db.Column(
        db.Numeric(12, 3),
        nullable=False
    )

    # Purchase price per received unit
    unit_cost = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    # Total amount paid for this delivery
    total_cost = db.Column(
        db.Numeric(12, 2),
        nullable=False
    )

    supplier = db.Column(
        db.String(100)
    )

    received_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    def __repr__(self):
        return f"<Delivery {self.delivery_code}>"
