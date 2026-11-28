-- MediSafe database schema (postgresql)
-- Generated from backend/app/models.py by `flask --app run export-schema`. Do not edit by hand.
-- The app creates these tables itself on start-up (db.create_all); this file documents them.


-- food_interaction: Published food/drink interaction for an ingredient (e.g. alcohol, grapefruit, dairy), with a source.
CREATE TABLE food_interaction (
    id SERIAL NOT NULL,
    ingredient VARCHAR(120) NOT NULL,
    food VARCHAR(120) NOT NULL,
    severity VARCHAR(10) NOT NULL,
    advice VARCHAR(255) NOT NULL,
    source VARCHAR(160) NOT NULL,
    PRIMARY KEY (id)
);
CREATE INDEX ix_food_interaction_ingredient ON food_interaction (ingredient);

-- generic: Generic (active ingredient) monograph, from the CSV import pipeline or admin edits.
CREATE TABLE generic (
    id SERIAL NOT NULL,
    source_id VARCHAR(20),
    name VARCHAR(255) NOT NULL,
    name_key VARCHAR(255),
    drug_class VARCHAR(255),
    indication VARCHAR(255),
    interaction_text TEXT,
    contraindication_text TEXT,
    therapeutic_class VARCHAR(255),
    indication_text TEXT,
    pharmacology TEXT,
    side_effects TEXT,
    precautions TEXT,
    pregnancy TEXT,
    storage TEXT,
    source VARCHAR(120),
    PRIMARY KEY (id)
);
CREATE INDEX ix_generic_name_key ON generic (name_key);

-- ingredient_limit: Published maximum daily dose of an ingredient (imported or admin-entered, always with a source).
CREATE TABLE ingredient_limit (
    id SERIAL NOT NULL,
    ingredient VARCHAR(120) NOT NULL,
    max_daily_mg FLOAT NOT NULL,
    source VARCHAR(160) NOT NULL,
    note VARCHAR(255),
    PRIMARY KEY (id),
    UNIQUE (ingredient)
);

-- known_interaction: Verified drug-interaction record (imported dataset or added by an admin from a published source).
CREATE TABLE known_interaction (
    id SERIAL NOT NULL,
    generic_a VARCHAR(120) NOT NULL,
    generic_b VARCHAR(120) NOT NULL,
    severity VARCHAR(20) NOT NULL,
    text VARCHAR(255),
    source VARCHAR(120),
    PRIMARY KEY (id)
);
CREATE INDEX ix_known_pair ON known_interaction (generic_a, generic_b);

-- product: Medicine catalogue (shared by all users). Filled by the CSV import pipeline (seed.py) or by admins.
CREATE TABLE product (
    id SERIAL NOT NULL,
    source_id VARCHAR(20),
    brand VARCHAR(120) NOT NULL,
    generic VARCHAR(255) NOT NULL,
    strength VARCHAR(120),
    form VARCHAR(80),
    maker VARCHAR(120),
    type VARCHAR(20),
    price FLOAT,
    package VARCHAR(255),
    source VARCHAR(40),
    price_source VARCHAR(120),
    price_updated VARCHAR(10),
    is_demo BOOLEAN,
    PRIMARY KEY (id)
);
CREATE INDEX ix_product_brand ON product (brand);
CREATE INDEX ix_product_form ON product (form);
CREATE INDEX ix_product_generic ON product (generic);
CREATE INDEX ix_product_is_demo ON product (is_demo);
CREATE INDEX ix_product_source_id ON product (source_id);

-- rate_counter: Requests in one rate-limit window (ratelimit.py). Holds no request content, only a bucket and user id / IP.
CREATE TABLE rate_counter (
    id SERIAL NOT NULL,
    key VARCHAR(120) NOT NULL,
    "window" INTEGER NOT NULL,
    count INTEGER NOT NULL,
    PRIMARY KEY (id),
    CONSTRAINT uq_rate_window UNIQUE (key, "window")
);
CREATE INDEX ix_rate_counter_window ON rate_counter ("window");

-- search_log: Anonymous search terms (no user id) for the admin "most searched" report.
CREATE TABLE search_log (
    id SERIAL NOT NULL,
    term VARCHAR(100),
    created TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id)
);
CREATE INDEX ix_search_log_term ON search_log (term);

-- user
CREATE TABLE "user" (
    id SERIAL NOT NULL,
    name VARCHAR(120) NOT NULL,
    email VARCHAR(120) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    phone VARCHAR(20),
    dob VARCHAR(10),
    gender VARCHAR(10),
    blood VARCHAR(4),
    height FLOAT,
    weight FLOAT,
    allergies JSON,
    conditions JSON,
    ec_name VARCHAR(120),
    ec_phone VARCHAR(20),
    chronic_conditions JSON,
    medical_history TEXT,
    photo BYTEA,
    photo_type VARCHAR(20),
    role VARCHAR(10),
    created TIMESTAMP WITHOUT TIME ZONE,
    disabled BOOLEAN,
    PRIMARY KEY (id),
    UNIQUE (email)
);

-- activity
CREATE TABLE activity (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    text VARCHAR(255),
    created TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES "user" (id)
);
CREATE INDEX ix_activity_user_id ON activity (user_id);

-- audit_log: Every admin change. Stores what changed in the catalogue/accounts, never patient health data.
CREATE TABLE audit_log (
    id SERIAL NOT NULL,
    admin_id INTEGER,
    action VARCHAR(40) NOT NULL,
    entity VARCHAR(40) NOT NULL,
    entity_id INTEGER,
    detail JSON,
    created TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(admin_id) REFERENCES "user" (id) ON DELETE SET NULL
);
CREATE INDEX ix_audit_log_admin_id ON audit_log (admin_id);
CREATE INDEX ix_audit_log_created ON audit_log (created);

-- data_report: A patient's report that some medicine information looks wrong. Reviewed by admins.
CREATE TABLE data_report (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    product_id INTEGER,
    field VARCHAR(40),
    message VARCHAR(1000) NOT NULL,
    status VARCHAR(10),
    admin_note VARCHAR(500),
    created TIMESTAMP WITHOUT TIME ZONE,
    resolved TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES "user" (id),
    FOREIGN KEY(product_id) REFERENCES product (id) ON DELETE SET NULL
);
CREATE INDEX ix_data_report_status ON data_report (status);
CREATE INDEX ix_data_report_user_id ON data_report (user_id);

-- notification
CREATE TABLE notification (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    type VARCHAR(20),
    title VARCHAR(200),
    text VARCHAR(255),
    created DATE,
    read BOOLEAN,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES "user" (id)
);
CREATE INDEX ix_notification_user_id ON notification (user_id);

-- password_reset_token: One-time password reset link. Only a SHA-256 hash of the token is stored.
CREATE TABLE password_reset_token (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    token_hash VARCHAR(64) NOT NULL,
    expires TIMESTAMP WITHOUT TIME ZONE NOT NULL,
    used BOOLEAN,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES "user" (id),
    UNIQUE (token_hash)
);
CREATE INDEX ix_password_reset_token_user_id ON password_reset_token (user_id);

-- price_record: Every listed price a product has had, with its source and date (newest = the product's current price).
CREATE TABLE price_record (
    id SERIAL NOT NULL,
    product_id INTEGER NOT NULL,
    price FLOAT,
    package VARCHAR(255),
    unit_price FLOAT,
    unit VARCHAR(10),
    source VARCHAR(120) NOT NULL,
    price_date VARCHAR(10),
    created TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(product_id) REFERENCES product (id) ON DELETE CASCADE
);
CREATE INDEX ix_price_record_product_id ON price_record (product_id);

-- record
CREATE TABLE record (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    title VARCHAR(200) NOT NULL,
    category VARCHAR(20) NOT NULL,
    record_date VARCHAR(10),
    original_name VARCHAR(255),
    stored_name VARCHAR(64),
    note VARCHAR(255),
    extracted JSON,
    file_data BYTEA,
    created TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES "user" (id)
);
CREATE INDEX ix_record_user_id ON record (user_id);

-- site_content: Site text admins can edit (FAQ, About). Missing key = the website shows its built-in text.
CREATE TABLE site_content (
    id SERIAL NOT NULL,
    key VARCHAR(40) NOT NULL,
    value JSON NOT NULL,
    updated TIMESTAMP WITHOUT TIME ZONE,
    updated_by INTEGER,
    PRIMARY KEY (id),
    UNIQUE (key),
    FOREIGN KEY(updated_by) REFERENCES "user" (id) ON DELETE SET NULL
);

-- prescription: A prescription the patient has reviewed and confirmed. Built from a Record (uploaded file) or typed in.
CREATE TABLE prescription (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    record_id INTEGER,
    title VARCHAR(200) NOT NULL,
    doctor VARCHAR(120),
    patient_name VARCHAR(120),
    rx_date VARCHAR(10),
    notes VARCHAR(500),
    source VARCHAR(20),
    created TIMESTAMP WITHOUT TIME ZONE,
    updated TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES "user" (id),
    UNIQUE (record_id),
    FOREIGN KEY(record_id) REFERENCES record (id) ON DELETE SET NULL
);
CREATE INDEX ix_prescription_rx_date ON prescription (rx_date);
CREATE INDEX ix_prescription_user_id ON prescription (user_id);

-- prescription_item: One medicine line, exactly as confirmed by the patient. Unknown values stay null (never inferred).
CREATE TABLE prescription_item (
    id SERIAL NOT NULL,
    prescription_id INTEGER NOT NULL,
    position INTEGER,
    raw_text VARCHAR(255),
    name VARCHAR(120) NOT NULL,
    product_id INTEGER,
    generic VARCHAR(255),
    strength VARCHAR(60),
    form VARCHAR(80),
    dose VARCHAR(60),
    frequency VARCHAR(60),
    morning FLOAT,
    noon FLOAT,
    evening FLOAT,
    night FLOAT,
    duration_text VARCHAR(60),
    duration_days INTEGER,
    meal VARCHAR(10),
    instructions VARCHAR(255),
    uncertain BOOLEAN,
    PRIMARY KEY (id),
    FOREIGN KEY(prescription_id) REFERENCES prescription (id) ON DELETE CASCADE,
    FOREIGN KEY(product_id) REFERENCES product (id) ON DELETE SET NULL
);
CREATE INDEX ix_prescription_item_prescription_id ON prescription_item (prescription_id);

-- medication
CREATE TABLE medication (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    name VARCHAR(120) NOT NULL,
    ingredient VARCHAR(120),
    strength VARCHAR(40),
    dose VARCHAR(60),
    freq VARCHAR(60),
    start VARCHAR(10),
    "end" VARCHAR(10),
    status VARCHAR(10),
    prescription_item_id INTEGER,
    slots JSON,
    reminders BOOLEAN,
    PRIMARY KEY (id),
    FOREIGN KEY(user_id) REFERENCES "user" (id),
    FOREIGN KEY(prescription_item_id) REFERENCES prescription_item (id) ON DELETE SET NULL
);
CREATE INDEX ix_medication_user_id ON medication (user_id);

-- dose_log: What the patient recorded for one scheduled dose. Nothing is ever logged automatically.
CREATE TABLE dose_log (
    id SERIAL NOT NULL,
    user_id INTEGER NOT NULL,
    medication_id INTEGER NOT NULL,
    date VARCHAR(10) NOT NULL,
    slot VARCHAR(10) NOT NULL,
    status VARCHAR(10) NOT NULL,
    snooze_until VARCHAR(5),
    at TIMESTAMP WITHOUT TIME ZONE,
    PRIMARY KEY (id),
    CONSTRAINT uq_dose_once UNIQUE (medication_id, date, slot),
    FOREIGN KEY(user_id) REFERENCES "user" (id),
    FOREIGN KEY(medication_id) REFERENCES medication (id) ON DELETE CASCADE
);
CREATE INDEX ix_dose_log_date ON dose_log (date);
CREATE INDEX ix_dose_log_medication_id ON dose_log (medication_id);
CREATE INDEX ix_dose_log_user_id ON dose_log (user_id);
