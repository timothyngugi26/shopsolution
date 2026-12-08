
from datetime import datetime
from extensions import db


class Sale(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    sale_code = db.Column(
        db.String(30),
        unique=True,
        nullable=False
    )

    attendant_name = db.Column(
        db.String(100),
        nullable=False
    )

    payment_method = db.Column(
        db.String(30),
        nullable=False
    )

    total_amount = db.Column(
        db.Numeric(12, 2),
        nullable=False,
        default=0
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    def __repr__(self):
        return f"<Sale {self.sale_code}>"
