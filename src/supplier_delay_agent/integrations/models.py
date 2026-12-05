from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _validate_identifier(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("identifier must not be blank")
    return value


def _validate_unit(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("unit must not be blank")
    return value


class Quantity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: Decimal = Field(ge=0)
    unit: str

    @field_validator("value")
    @classmethod
    def value_must_be_finite(cls, value: Decimal) -> Decimal:
        if not value.is_finite():
            raise ValueError("quantity must be finite")
        return value

    @field_validator("unit")
    @classmethod
    def unit_must_not_be_blank(cls, value: str) -> str:
        return _validate_unit(value)


class PurchaseOrderLine(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material_id: str
    quantity: Quantity

    @field_validator("material_id")
    @classmethod
    def material_id_must_not_be_blank(cls, value: str) -> str:
        return _validate_identifier(value)


class PurchaseOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purchase_order_id: str
    original_delivery_date: date
    materials: list[PurchaseOrderLine] = Field(min_length=1)

    @field_validator("purchase_order_id")
    @classmethod
    def purchase_order_id_must_not_be_blank(cls, value: str) -> str:
        return _validate_identifier(value)


class MaterialInventory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    material_id: str
    available: Quantity
    daily_consumption: Quantity

    @field_validator("material_id")
    @classmethod
    def material_id_must_not_be_blank(cls, value: str) -> str:
        return _validate_identifier(value)

    @model_validator(mode="after")
    def quantities_must_use_matching_units(self) -> "MaterialInventory":
        if self.available.unit != self.daily_consumption.unit:
            raise ValueError("inventory and consumption units must match")
        return self
