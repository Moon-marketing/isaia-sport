from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Variant:
    size: str = ""
    color: str = ""
    quantity: int = 0
    sku: str = ""
    barcode: str = ""
    price: str = ""
    cost: str = ""


@dataclass
class Product:
    title: str
    vendor: str = ""
    sku: str = ""
    color: str = ""
    color_code: str = ""
    gender: str = "Unisex"
    activity: str = ""
    product_type: str = ""
    price: str = ""
    cost: str = ""
    image_url: str = ""
    tags: list[str] = field(default_factory=list)
    variants: list[Variant] = field(default_factory=list)
    notes: str = ""

    def ensure_variant(self) -> None:
        if self.variants:
            return
        self.variants.append(
            Variant(
                size="OS",
                color=self.color or "Unico",
                quantity=0,
                sku=self.sku,
                price=self.price,
                cost=self.cost,
            )
        )
