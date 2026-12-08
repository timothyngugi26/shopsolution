
from datetime import datetime
from extensions import db


class StockMovement(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    batch_id = db.Column(
        db.Integer,
        db.ForeignKey("batch.id"),
        nullable=False
    )

    delivery_id = db.Column(
        db.Integer,
        db.ForeignKey("delivery.id"),
        nullable=True
    )

    movement_type = db.Column(
        db.String(30),
        nullable=False
    )

    quantity_delta = db.Column(
        db.Numeric(12, 3),
        nullable=False
    )

    reason = db.Column(db.String(200))

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    def __repr__(self):
        return (
            f"<StockMovement "
            f"{self.movement_type}: {self.quantity_delta}>"
        )
