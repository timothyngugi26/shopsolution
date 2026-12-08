
from datetime import datetime
from extensions import db


class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)

    code = db.Column(
        db.String(20),
        unique=True,
        nullable=False
    )

    brand = db.Column(
        db.String(100),
        nullable=False
    )

    name = db.Column(
        db.String(100),
        nullable=False
    )

    unit = db.Column(
        db.String(20),
        nullable=False
    )

    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    units = db.relationship(
        "ProductUnit",
        backref="product",
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Product {self.brand} {self.name}>"

    @property
    def display_name(self):
        return f"{self.brand} {self.name}"
