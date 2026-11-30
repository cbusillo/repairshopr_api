from dataclasses import dataclass, field
from datetime import datetime

from repairshopr_api.base.fields import related_field
from repairshopr_api.base.model import BaseModel
from repairshopr_api.models.customer import Customer
from repairshopr_api.models.invoice import Invoice


@dataclass
class Payment(BaseModel):
    created_at: datetime | None = None
    updated_at: datetime | None = None
    success: bool | None = None
    payment_amount: float | None = None
    invoice_ids: list[int] = field(default_factory=list)
    ref_num: str | None = None
    applied_at: datetime | None = None
    payment_method: str | None = None
    transaction_response: str | None = None
    signature_date: datetime | None = None
    customer: Customer | None = None

    @related_field(Invoice)
    def invoices(self) -> list[Invoice]:
        pass
