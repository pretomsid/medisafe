"""Database টেবিল। প্রতিটা model-এর to_dict() ঠিক করে frontend কোন নামে data পাবে।
Frontend-এর field নাম বদলালে শুধু to_dict() বদলালেই চলবে।"""
from datetime import date, datetime

from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash

db = SQLAlchemy()


def iso(d):
    return d.isoformat() if d else ""


class DoseLog(db.Model):
    """What the patient recorded for one scheduled dose. Nothing is ever logged automatically."""
    __table_args__ = (db.UniqueConstraint("medication_id", "date", "slot", name="uq_dose_once"),)
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    medication_id = db.Column(db.Integer, db.ForeignKey("medication.id", ondelete="CASCADE"), nullable=False, index=True)
    date = db.Column(db.String(10), nullable=False, index=True)
    slot = db.Column(db.String(10), nullable=False)
    status = db.Column(db.String(10), nullable=False)       # taken / missed / snoozed
    snooze_until = db.Column(db.String(5))                  # HH:MM
    at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    def to_dict(self):
        return {"id": self.id, "medication_id": self.medication_id, "date": self.date, "slot": self.slot,
                "status": self.status, "snooze_until": self.snooze_until or "",
                "at": self.at.isoformat() if self.at else ""}


class User(db.Model):
    # usernames are unique whatever their case; created on existing databases too (by _add_missing_columns)
    __table_args__ = (db.Index("ux_user_username_lower", db.func.lower(db.text("username")), unique=True),)
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    username = db.Column(db.String(30), unique=True)          # lower-case; NULL for accounts made before usernames
    password_hash = db.Column(db.String(255), nullable=False)
    email_verified = db.Column(db.Boolean, default=False)      # accounts from before verification: set True (legacy)
    email_verified_at = db.Column(db.DateTime)
    phone = db.Column(db.String(20))
    dob = db.Column(db.String(10))
    gender = db.Column(db.String(10))
    blood = db.Column(db.String(4))
    height = db.Column(db.Float)
    weight = db.Column(db.Float)
    allergies = db.Column(db.JSON, default=list)
    conditions = db.Column(db.JSON, default=list)
    ec_name = db.Column(db.String(120))
    ec_phone = db.Column(db.String(20))
    chronic_conditions = db.Column(db.JSON, default=list)   # long-term conditions (conditions = other/current ones)
    medical_history = db.Column(db.Text)                    # free text: past illnesses, surgeries, hospital stays
    photo = db.deferred(db.Column(db.LargeBinary))          # profile photo, served only to the owner
    photo_type = db.Column(db.String(20))
    role = db.Column(db.String(10), default="patient")        # "patient" or "admin"
    created = db.Column(db.DateTime, default=datetime.now)
    disabled = db.Column(db.Boolean, default=False)          # set by an admin; blocks login

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)

    def to_dict(self):
        return {"name": self.name, "email": self.email, "username": self.username or "",
                "emailVerified": bool(self.email_verified), "phone": self.phone or "",
                "dob": self.dob or "", "gender": self.gender or "", "blood": self.blood or "",
                "height": self.height, "weight": self.weight,
                "allergies": self.allergies or [], "conditions": self.conditions or [],
                "ecName": self.ec_name or "", "ecPhone": self.ec_phone or "", "role": self.role or "patient",
                "chronicConditions": self.chronic_conditions or [], "medicalHistory": self.medical_history or "",
                "hasPhoto": bool(self.photo_type)}


class Record(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(20), nullable=False)
    record_date = db.Column(db.String(10))
    original_name = db.Column(db.String(255))
    stored_name = db.Column(db.String(64))  # random নাম, আসল নাম দিয়ে disk-এ রাখা হয় না
    note = db.Column(db.String(255), default="")
    extracted = db.Column(db.JSON)                          # AI-read prescription (suggestion only, user confirms)
    file_data = db.deferred(db.Column(db.LargeBinary))      # file bytes kept in the DB so it survives serverless /tmp loss
    created = db.Column(db.DateTime, default=datetime.now)

    def to_dict(self):
        return {"id": self.id, "title": self.title, "cat": self.category,
                "date": self.record_date or "", "file": self.original_name or "", "note": self.note or "",
                "extracted": self.extracted}


class Medication(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    name = db.Column(db.String(120), nullable=False)
    ingredient = db.Column(db.String(120))
    strength = db.Column(db.String(40))
    dose = db.Column(db.String(60))
    freq = db.Column(db.String(60))
    start = db.Column(db.String(10))
    end = db.Column(db.String(10))
    status = db.Column(db.String(10), default="Current")  # বন্ধ হলে delete না করে "Previous" (history থাকে)
    prescription_item_id = db.Column(db.Integer, db.ForeignKey("prescription_item.id", ondelete="SET NULL"))
    # Reminder slots: [{"slot": "morning", "time": "08:00", "qty": 1}]. Only from the prescription or the user.
    slots = db.Column(db.JSON)
    reminders = db.Column(db.Boolean, default=False)

    FIELDS = ["name", "ingredient", "strength", "dose", "freq", "start", "end", "status"]

    def to_dict(self):
        return {"id": self.id, **{f: getattr(self, f) or "" for f in self.FIELDS},
                "slots": self.slots or [], "reminders": bool(self.reminders),
                "prescription_item_id": self.prescription_item_id}


# Shown when an imported product has no price source/date of its own.
PRICE_SNAPSHOT_SOURCE = "Imported dataset (listed price, not live)"
PRICE_SNAPSHOT_DATE = ""


PRICE_STALE_DAYS = 180


def price_status(updated):
    """"date_unknown" (no price date at the source), "outdated" (older than PRICE_STALE_DAYS) or "dated"."""
    try:
        d = date.fromisoformat(str(updated)[:10])
    except (TypeError, ValueError):
        return "date_unknown"
    return "outdated" if (date.today() - d).days > PRICE_STALE_DAYS else "dated"


class Product(db.Model):
    """Medicine catalogue (shared by all users). Filled by the CSV import pipeline (seed.py) or by admins.
    is_demo marks the fictional demo catalogue, which the UI always badges as DEMO."""
    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.String(20), index=True)          # id in the source dataset, if it has one
    brand = db.Column(db.String(120), nullable=False, index=True)
    generic = db.Column(db.String(255), nullable=False, index=True)
    strength = db.Column(db.String(120))
    form = db.Column(db.String(80), index=True)
    maker = db.Column(db.String(120))
    type = db.Column(db.String(20), default="allopathic")
    price = db.Column(db.Float)                               # package-এর প্রথম তালিকাভুক্ত দাম (৳)
    package = db.Column(db.String(255))                       # যেমন "Unit Price: ৳ 15.00,(20's pack...)"
    source = db.Column(db.String(40), default="imported")      # import label, "admin" or "demo"
    price_source = db.Column(db.String(120))                  # empty = the bundled MedEx snapshot
    price_updated = db.Column(db.String(10))                  # YYYY-MM-DD
    is_demo = db.Column(db.Boolean, default=False, index=True)
    # Provenance (Priority 1). source_id holds the source's record id (e.g. the HF "brand id").
    slug = db.Column(db.String(120))
    source_url = db.Column(db.String(255))
    retrieved_at = db.Column(db.String(25))                   # when the source file / API answer was fetched (ISO)
    imported_at = db.Column(db.DateTime)
    raw = db.deferred(db.Column(db.JSON))                     # the original source record, for audit
    # Registry verification (sources/dgda.py): unverified | possible_match | verified_registry | not_matched |
    # listed_oushodh (legacy optional provider)
    dgda_status = db.Column(db.String(20), default="unverified")
    dgda_ref = db.Column(db.String(120))
    dgda_checked_at = db.Column(db.String(25))
    oushodh_id = db.Column(db.String(64), index=True)
    therapeutic_class = db.Column(db.String(255))
    # Set when a record from a supplementary source is the same product as a primary-source record (e.g. an HF row
    # with the same MedEx id as a BDDrugBank row). Superseded rows are kept for provenance but left out of search,
    # matching and price comparison.
    superseded_by = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="SET NULL"), index=True)
    supersede_reason = db.Column(db.String(160))
    # Hybrid catalogue (sources/medex/sync.py). data_status: original (as imported, the default) | scraped_update
    # (an original record whose price was updated from a verified MedEx page) | scraped_new (added from MedEx).
    data_status = db.Column(db.String(20), default="original")
    last_price_update = db.Column(db.String(25))              # ISO time of the last successful price update by sync
    last_scrape_attempt = db.Column(db.String(25))            # ISO time of the last MedEx sync attempt
    last_scrape_result = db.Column(db.String(20))             # updated | unchanged | not_found | mismatch | ...

    __table_args__ = (db.Index("ix_product_source_record", "source", "source_id"),)

    @classmethod
    def active(cls):
        """Products shown to patients: everything not superseded by a primary-source record."""
        return cls.query.filter(cls.superseded_by.is_(None))

    def to_dict(self):
        return {"id": self.id, "brand": self.brand, "generic": self.generic, "strength": self.strength,
                "form": self.form, "maker": self.maker, "type": self.type, "price": self.price,
                "package": self.package or "",
                "price_source": self.price_source or PRICE_SNAPSHOT_SOURCE,
                "price_updated": self.price_updated or PRICE_SNAPSHOT_DATE, "is_demo": bool(self.is_demo),
                "dgda_status": self.dgda_status or "unverified", "dgda_ref": self.dgda_ref or "",
                "dgda_checked_at": self.dgda_checked_at or "", "data_source": self.source or "",
                "therapeutic_class": self.therapeutic_class or "",
                "price_status": price_status(self.price_updated),
                "data_status": self.data_status or "original", "last_price_update": self.last_price_update or "",
                "last_scrape_attempt": self.last_scrape_attempt or "",
                "last_scrape_result": self.last_scrape_result or ""}


class PriceRecord(db.Model):
    """Every listed price a product has had, with its source and date (newest = the product's current price).
    Written when a catalogue is imported, the demo set is loaded, or an admin changes a price."""
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False, index=True)
    price = db.Column(db.Float)                               # pack price as listed (Tk)
    package = db.Column(db.String(255))
    unit_price = db.Column(db.Float)                          # per tablet / ml / gm / dose, when it can be read
    unit = db.Column(db.String(10))
    source = db.Column(db.String(120), nullable=False)
    price_date = db.Column(db.String(10))                     # date of the price at its source (YYYY-MM-DD)
    created = db.Column(db.DateTime, default=datetime.now)
    currency = db.Column(db.String(3), default="BDT")
    price_kind = db.Column(db.String(20), default="listed")   # listed_dataset | oushodh | admin | listed

    def to_dict(self):
        return {"id": self.id, "product_id": self.product_id, "price": self.price, "package": self.package or "",
                "unit_price": self.unit_price, "unit": self.unit, "source": self.source, "date": self.price_date or "",
                "currency": self.currency or "BDT", "kind": self.price_kind or "listed",
                "recorded": self.created.isoformat(timespec="minutes") if self.created else ""}


class SyncRun(db.Model):
    """One MedEx catalogue sync run (sources/medex/sync.py): what was attempted and what happened, never page text."""
    id = db.Column(db.Integer, primary_key=True)
    started = db.Column(db.DateTime, default=datetime.now, index=True)
    finished = db.Column(db.DateTime)
    trigger = db.Column(db.String(20))                        # cli | schedule | admin | test
    dry_run = db.Column(db.Boolean, default=False)
    status = db.Column(db.String(20))                         # done | stopped_blocked | stopped_failures | not_authorized ...
    counts = db.Column(db.JSON)
    details = db.Column(db.JSON)                              # per-product outcomes (capped), for admin review

    def to_dict(self, details=False):
        d = {"id": self.id, "started": self.started.isoformat(timespec="seconds") if self.started else "",
             "finished": self.finished.isoformat(timespec="seconds") if self.finished else "",
             "trigger": self.trigger or "", "dry_run": bool(self.dry_run), "status": self.status or "",
             "counts": self.counts or {}}
        if details:
            d["details"] = self.details or []
        return d


class Generic(db.Model):
    """Generic (active ingredient) monograph, from the CSV import pipeline or admin edits.
    interaction/contraindication লেখা monograph-এর বর্ণনা, কোনো risk label নয়।"""
    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.String(20))
    name = db.Column(db.String(255), nullable=False)
    name_key = db.Column(db.String(255), index=True)          # ছোট হাতের, খোঁজার জন্য
    drug_class = db.Column(db.String(255))
    indication = db.Column(db.String(255))
    interaction_text = db.Column(db.Text)
    contraindication_text = db.Column(db.Text)
    # Monograph sections (imported dataset, HTML stripped). Shown as published; never AI-generated.
    therapeutic_class = db.Column(db.String(255))
    indication_text = db.Column(db.Text)
    pharmacology = db.Column(db.Text)
    side_effects = db.Column(db.Text)
    precautions = db.Column(db.Text)
    pregnancy = db.Column(db.Text)
    storage = db.Column(db.Text)
    source = db.Column(db.String(120))
    # Mapping of this ingredient name to the DDInter drug list (normalize.match_ingredient).
    # match_status: exact | normalized | synonym | candidate | unmatched | "" (not mapped yet)
    ddinter_name = db.Column(db.String(120))
    ddinter_id = db.Column(db.String(20))
    match_status = db.Column(db.String(12), index=True)
    match_method = db.Column(db.String(80))
    match_reviewed_by = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"))

    def to_dict(self):
        return {"id": self.id, "name": self.name, "drug_class": self.drug_class or "",
                "therapeutic_class": self.therapeutic_class or "", "indication": self.indication or "",
                "indication_text": self.indication_text or "", "pharmacology": self.pharmacology or "",
                "side_effects": self.side_effects or "", "precautions": self.precautions or "",
                "contraindications": self.contraindication_text or "", "interactions": self.interaction_text or "",
                "pregnancy": self.pregnancy or "", "storage": self.storage or "",
                "source": self.source or "Imported monograph"}


class KnownInteraction(db.Model):
    """Verified drug-interaction record (imported dataset or added by an admin from a published source)."""
    __table_args__ = (db.Index("ix_known_pair", "generic_a", "generic_b"),)
    id = db.Column(db.Integer, primary_key=True)
    generic_a = db.Column(db.String(120), nullable=False)  # সবসময় ছোট নামটা a-তে (A+B = B+A)
    generic_b = db.Column(db.String(120), nullable=False)
    severity = db.Column(db.String(20), nullable=False)    # low / moderate / high / unknown (recorded, not graded)
    text = db.Column(db.String(255))
    source = db.Column(db.String(120))
    external_id = db.Column(db.String(60), index=True)     # e.g. "DDInter20|DDInter1951" for DDInter 2.0 records
    level_raw = db.Column(db.String(20))                   # severity as the source writes it (Major, Unknown ...)
    mechanism = db.Column(db.Text)                         # only when the source gives it
    management = db.Column(db.Text)
    source_url = db.Column(db.String(255))
    license = db.Column(db.String(60))
    verified_at = db.Column(db.String(25))                 # source retrieval / import date


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    type = db.Column(db.String(20))
    title = db.Column(db.String(200))
    text = db.Column(db.String(255))
    created = db.Column(db.Date, default=date.today)
    read = db.Column(db.Boolean, default=False)

    def to_dict(self):
        return {"id": self.id, "type": self.type, "title": self.title, "text": self.text,
                "date": iso(self.created), "read": self.read}


class Activity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    text = db.Column(db.String(255))
    created = db.Column(db.DateTime, default=datetime.now)

    def to_dict(self):
        return {"text": self.text, "date": self.created.date().isoformat()}


def log(user_id, text):
    db.session.add(Activity(user_id=user_id, text=text))


class PasswordResetToken(db.Model):
    """One-time password reset link. Only a SHA-256 hash of the token is stored."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    token_hash = db.Column(db.String(64), unique=True, nullable=False)
    expires = db.Column(db.DateTime, nullable=False)
    used = db.Column(db.Boolean, default=False)


class PendingRegistration(db.Model):
    """A registration waiting for its email code. The account (User) is only created once the code is entered.
    Only a salted SHA-256 hash of the code is stored, never the code itself."""
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    username = db.Column(db.String(30), unique=True, nullable=False)
    name = db.Column(db.String(120), nullable=False)
    phone = db.Column(db.String(20))
    password_hash = db.Column(db.String(255), nullable=False)
    otp_salt = db.Column(db.String(32), nullable=False)
    otp_hash = db.Column(db.String(64), nullable=False)
    otp_expires = db.Column(db.DateTime, nullable=False)
    attempts = db.Column(db.Integer, default=0)        # wrong codes for the current code
    sends = db.Column(db.Integer, default=1)           # codes sent for this registration
    last_sent_at = db.Column(db.DateTime, nullable=False)
    created = db.Column(db.DateTime, default=datetime.now)


class SearchLog(db.Model):
    """Anonymous search terms (no user id) for the admin "most searched" report."""
    id = db.Column(db.Integer, primary_key=True)
    term = db.Column(db.String(100), index=True)
    created = db.Column(db.DateTime, default=datetime.now)


class Prescription(db.Model):
    """A prescription the patient has reviewed and confirmed. Built from a Record (uploaded file) or typed in."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    record_id = db.Column(db.Integer, db.ForeignKey("record.id", ondelete="SET NULL"), unique=True)
    title = db.Column(db.String(200), nullable=False)
    doctor = db.Column(db.String(120))
    patient_name = db.Column(db.String(120))
    rx_date = db.Column(db.String(10), index=True)
    notes = db.Column(db.String(500))
    source = db.Column(db.String(20))            # ocria-nano-1 / manual
    created = db.Column(db.DateTime, default=datetime.now)
    updated = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    items = db.relationship("PrescriptionItem", backref="prescription", cascade="all, delete-orphan",
                            order_by="PrescriptionItem.position")

    def to_dict(self, items=True):
        d = {"id": self.id, "record_id": self.record_id, "title": self.title, "doctor": self.doctor or "",
             "patient_name": self.patient_name or "", "rx_date": self.rx_date or "", "notes": self.notes or "",
             "source": self.source or "", "created": self.created.isoformat() if self.created else "",
             "item_count": len(self.items)}
        if items:
            d["items"] = [i.to_dict() for i in self.items]
        return d


class PrescriptionItem(db.Model):
    """One medicine line, exactly as confirmed by the patient. Unknown values stay null (never inferred)."""
    id = db.Column(db.Integer, primary_key=True)
    prescription_id = db.Column(db.Integer, db.ForeignKey("prescription.id", ondelete="CASCADE"), nullable=False, index=True)
    position = db.Column(db.Integer, default=0)
    raw_text = db.Column(db.String(255))         # the line as it was read from the paper
    name = db.Column(db.String(120), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="SET NULL"))
    generic = db.Column(db.String(255))
    strength = db.Column(db.String(60))
    form = db.Column(db.String(80))
    dose = db.Column(db.String(60))              # as written, e.g. "1 tablet"
    frequency = db.Column(db.String(60))         # as written, e.g. "1+0+1"
    morning = db.Column(db.Float)                # units per slot when the pattern is explicit, else null
    noon = db.Column(db.Float)
    evening = db.Column(db.Float)
    night = db.Column(db.Float)
    duration_text = db.Column(db.String(60))
    duration_days = db.Column(db.Integer)        # null = not specified on the prescription
    meal = db.Column(db.String(10))              # "before" / "after" / "" (not specified)
    instructions = db.Column(db.String(255))
    uncertain = db.Column(db.Boolean, default=False)

    SLOTS = ("morning", "noon", "evening", "night")

    def pattern(self):
        vals = [getattr(self, s) for s in self.SLOTS]
        return None if all(v is None for v in vals) else {s: (v or 0) for s, v in zip(self.SLOTS, vals)}

    def to_dict(self):
        return {"id": self.id, "position": self.position, "raw_text": self.raw_text or "", "name": self.name,
                "product_id": self.product_id, "generic": self.generic or "", "strength": self.strength or "",
                "form": self.form or "", "dose": self.dose or "", "frequency": self.frequency or "",
                "pattern": self.pattern(), "duration_text": self.duration_text or "",
                "duration_days": self.duration_days, "meal": self.meal or "", "instructions": self.instructions or "",
                "uncertain": bool(self.uncertain)}


class AuditLog(db.Model):
    """Every admin change. Stores what changed in the catalogue/accounts, never patient health data."""
    id = db.Column(db.Integer, primary_key=True)
    admin_id = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"), index=True)
    action = db.Column(db.String(40), nullable=False)       # create / update / delete / role / disable ...
    entity = db.Column(db.String(40), nullable=False)       # product / generic / interaction / user / report
    entity_id = db.Column(db.Integer)
    detail = db.Column(db.JSON)
    created = db.Column(db.DateTime, default=datetime.now, index=True)

    def to_dict(self, admin_email=""):
        return {"id": self.id, "admin": admin_email, "action": self.action, "entity": self.entity,
                "entity_id": self.entity_id, "detail": self.detail or {}, "created": self.created.isoformat()}


class DataReport(db.Model):
    """A patient's report that some medicine information looks wrong. Reviewed by admins."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("user.id"), nullable=False, index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="SET NULL"))
    field = db.Column(db.String(40))
    message = db.Column(db.String(1000), nullable=False)
    status = db.Column(db.String(10), default="open", index=True)     # open / resolved / rejected
    admin_note = db.Column(db.String(500))
    created = db.Column(db.DateTime, default=datetime.now)
    resolved = db.Column(db.DateTime)

    def to_dict(self):
        return {"id": self.id, "product_id": self.product_id, "field": self.field or "", "message": self.message,
                "status": self.status, "admin_note": self.admin_note or "",
                "created": self.created.isoformat() if self.created else "",
                "resolved": self.resolved.isoformat() if self.resolved else ""}


class IngredientLimit(db.Model):
    """Published maximum daily dose of an ingredient (imported or admin-entered, always with a source).
    Used only to warn when the combined daily amount from all listed medicines exceeds it."""
    id = db.Column(db.Integer, primary_key=True)
    ingredient = db.Column(db.String(120), unique=True, nullable=False)     # lower case generic name
    max_daily_mg = db.Column(db.Float, nullable=False)
    source = db.Column(db.String(160), nullable=False)
    note = db.Column(db.String(255))

    def to_dict(self):
        return {"id": self.id, "ingredient": self.ingredient, "max_daily_mg": self.max_daily_mg,
                "source": self.source, "note": self.note or ""}


class FoodInteraction(db.Model):
    """Published food/drink interaction for an ingredient (e.g. alcohol, grapefruit, dairy), with a source."""
    id = db.Column(db.Integer, primary_key=True)
    ingredient = db.Column(db.String(120), nullable=False, index=True)      # lower case generic name
    food = db.Column(db.String(120), nullable=False)
    severity = db.Column(db.String(10), nullable=False)                     # high / moderate / low
    advice = db.Column(db.String(255), nullable=False)
    source = db.Column(db.String(160), nullable=False)

    def to_dict(self):
        return {"id": self.id, "ingredient": self.ingredient, "food": self.food, "severity": self.severity,
                "advice": self.advice, "source": self.source}



class RateCounter(db.Model):
    """Requests in one rate-limit window (ratelimit.py). Holds no request content, only a bucket and user id / IP."""
    __table_args__ = (db.UniqueConstraint("key", "window", name="uq_rate_window"),)
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(120), nullable=False)
    window = db.Column(db.Integer, nullable=False, index=True)
    count = db.Column(db.Integer, default=0, nullable=False)



class SiteContent(db.Model):
    """Site text admins can edit (FAQ, About). Missing key = the website shows its built-in text."""
    id = db.Column(db.Integer, primary_key=True)
    key = db.Column(db.String(40), unique=True, nullable=False)
    value = db.Column(db.JSON, nullable=False)
    updated = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)
    updated_by = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"))

    def to_dict(self):
        return {"key": self.key, "value": self.value, "updated": self.updated.isoformat(timespec="minutes") if self.updated else ""}



class ProductIngredient(db.Model):
    """One active ingredient of a product, as written on the label, with its own strength when that can be read.
    A combination product has one row per ingredient, so every ingredient is checked for interactions."""
    __table_args__ = (db.Index("ix_product_ingredient_product", "product_id", "position"),)
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False)
    position = db.Column(db.Integer, default=0)
    source_name = db.Column(db.String(255), nullable=False)          # as written, e.g. "Metformin Hydrochloride"
    generic_id = db.Column(db.Integer, db.ForeignKey("generic.id", ondelete="SET NULL"), index=True)
    salt = db.Column(db.String(60))                                  # separated salt/ester/hydrate, if any
    strength_value = db.Column(db.Float)                             # null when it can't be read for this ingredient
    strength_unit = db.Column(db.String(12))
    per = db.Column(db.String(40))                                   # "5 ml", "vial" ... for per-volume strengths

    def to_dict(self):
        return {"position": self.position, "name": self.source_name, "generic_id": self.generic_id,
                "salt": self.salt or "", "strength_value": self.strength_value, "strength_unit": self.strength_unit or "",
                "per": self.per or ""}


class IngredientSynonym(db.Model):
    """Admin-reviewed mapping of an ingredient name to a substance name in another source (e.g. DDInter).
    Only status "verified" is used for matching; "rejected" records a reviewed look-alike."""
    id = db.Column(db.Integer, primary_key=True)
    name_key = db.Column(db.String(255), nullable=False, index=True)  # normalized ingredient name
    target = db.Column(db.String(120), nullable=False)               # name in the other source
    status = db.Column(db.String(10), nullable=False, default="verified")   # verified | rejected
    source = db.Column(db.String(120))
    reviewed_by = db.Column(db.Integer, db.ForeignKey("user.id", ondelete="SET NULL"))
    reviewed_at = db.Column(db.DateTime, default=datetime.now)

    def to_dict(self):
        return {"id": self.id, "name_key": self.name_key, "target": self.target, "status": self.status,
                "source": self.source or "",
                "reviewed_at": self.reviewed_at.isoformat(timespec="minutes") if self.reviewed_at else ""}


class ImportRun(db.Model):
    """One run of a dataset import: what was read (file, checksum, revision), what changed, and any errors."""
    id = db.Column(db.Integer, primary_key=True)
    source = db.Column(db.String(120), nullable=False)
    kind = db.Column(db.String(30), nullable=False)                  # hf_catalog | ddinter | oushodh | csv
    file = db.Column(db.String(255))
    sha256 = db.Column(db.String(64))
    revision = db.Column(db.String(64))
    started = db.Column(db.DateTime, default=datetime.now)
    finished = db.Column(db.DateTime)
    status = db.Column(db.String(10), default="running")             # running | ok | failed | dry-run
    counts = db.Column(db.JSON)
    errors = db.Column(db.JSON)
    triggered_by = db.Column(db.String(120))                         # "cli" or the admin's email

    def to_dict(self):
        iso = lambda d: d.isoformat(timespec="seconds") if d else ""
        return {"id": self.id, "source": self.source, "kind": self.kind, "file": self.file or "",
                "sha256": self.sha256 or "", "revision": self.revision or "", "started": iso(self.started),
                "finished": iso(self.finished), "status": self.status, "counts": self.counts or {},
                "errors": (self.errors or [])[:50], "triggered_by": self.triggered_by or ""}



class ClinicalInfo(db.Model):
    """Clinical label text for one product, exactly as the source gives it (never generated or merged).
    license_status "review_required": the redistribution rights of the underlying text are not confirmed, so it is
    kept out of the production database until a person reviews them."""
    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("product.id", ondelete="CASCADE"), nullable=False, unique=True)
    source = db.Column(db.String(160), nullable=False)
    source_url = db.Column(db.String(500))
    retrieved_at = db.Column(db.String(25))
    license = db.Column(db.String(160))
    license_status = db.Column(db.String(20), default="review_required")
    indications = db.Column(db.Text)
    composition = db.Column(db.Text)
    pharmacology = db.Column(db.Text)
    dosage = db.Column(db.Text)
    interaction = db.Column(db.Text)
    contraindications = db.Column(db.Text)
    side_effects = db.Column(db.Text)
    pregnancy_lactation = db.Column(db.Text)
    precautions = db.Column(db.Text)
    overdose = db.Column(db.Text)
    storage = db.Column(db.Text)

    FIELDS = ("indications", "composition", "pharmacology", "dosage", "interaction", "contraindications", "side_effects",
              "pregnancy_lactation", "precautions", "overdose", "storage")

    def to_dict(self):
        return {"source": self.source, "source_url": self.source_url or "", "retrieved_at": self.retrieved_at or "",
                "license": self.license or "", "license_status": self.license_status or "",
                **{f: getattr(self, f) or "" for f in self.FIELDS}}


class DgdaRegistryEntry(db.Model):
    """One concept of the DGDA registered-drugs FHIR ValueSet, exactly as published (code, display, system)."""
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(120), unique=True, nullable=False)
    display = db.Column(db.String(500))
    system = db.Column(db.String(255))
    valueset_url = db.Column(db.String(255))
    valueset_version = db.Column(db.String(60))
    retrieved_at = db.Column(db.String(25))
