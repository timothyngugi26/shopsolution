
from datetime import datetime
from extensions import db


class Batch(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    batch_code = db.Column(
        db.String(30),
        unique=True,
        nullable=False
    )

    product_id = db.Column(
        db.Integer,
        db.ForeignKey("product.id"),
        nullable=False,
        unique=True
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    def __repr__(self):
        return f"<Batch {self.batch_code}>"
