"""Structured MedEx data. Prices are the LISTED (maximum retail) prices printed by MedEx, not what a pharmacy
actually charges; nothing here is ever filled in when the page doesn't show it."""
from dataclasses import asdict, dataclass, field
from typing import Optional


@dataclass
class PackPrice:
    label: str                 # as written, e.g. "20's pack", "100 ml bottle"
    size: Optional[float]      # 20, 100 ... (None if the label has no number)
    unit: str                  # "unit" (tablets/capsules in a strip), "ml", "gm", "dose", ...
    price: float               # Tk for the whole pack


@dataclass
class MedexBrand:
    brand: str
    generic: str
    strength: str
    dosage_form: str
    manufacturer: str
    unit_price: Optional[float]              # per tablet/capsule, only when the page states "Unit Price"
    packs: list = field(default_factory=list)  # [PackPrice]
    source_url: str = ""

    def package_text(self):
        """Same text format as the catalogue's `package` column, so pricing.normalized_price can read it."""
        parts = [f"Unit Price: ৳ {self.unit_price:.2f}"] if self.unit_price is not None else []
        parts += [f"{p.label}: ৳ {p.price:.2f}" for p in self.packs]
        return ",".join(parts)


@dataclass
class PriceQuote:
    """One medicine's listed price, as returned to the cost calculator."""
    medicine_name: str
    brand_name: str
    generic_name: str
    strength: str
    dosage_form: str
    manufacturer: str
    listed_price: Optional[float]      # per price_unit; None = not listed (never estimated)
    price_unit: Optional[str]          # "unit" | "ml" | "gm" | "dose" | None
    pack_price: Optional[float]
    package: str
    source: str
    source_url: str
    fetched_at: str                    # when MediSafe got this price (ISO), "" if unknown
    last_updated: str                  # date of the price at its source (YYYY-MM-DD), "" if unknown
    data_status: str                   # fresh | cached | stale | unavailable | not_authorized | mismatch
    currency: str = "BDT"
    price_type: str = "listed"         # listed price, not the actual retail selling price

    def to_dict(self):
        return asdict(self)
