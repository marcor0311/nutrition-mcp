CREATE TABLE IF NOT EXISTS product (
    id INTEGER PRIMARY KEY,
    identity_key TEXT NOT NULL UNIQUE,
    name TEXT,
    brand TEXT,
    presentation TEXT,
    barcode TEXT,
    net_amount REAL CHECK (net_amount > 0),
    net_unit TEXT CHECK (net_unit IN ('g', 'ml')),
    portion_group_id TEXT REFERENCES portion_group (id),
    CHECK ((net_amount IS NULL) = (net_unit IS NULL))
);

CREATE TABLE IF NOT EXISTS product_label (
    id INTEGER PRIMARY KEY,
    product_id INTEGER NOT NULL REFERENCES product (id),
    file_id TEXT NOT NULL UNIQUE,
    file_name TEXT,
    source_sha256 TEXT,
    public_source_url TEXT,
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    serving_amount REAL CHECK (serving_amount > 0),
    serving_unit TEXT CHECK (serving_unit IN ('g', 'ml')),
    serving_description TEXT,
    servings_per_package REAL CHECK (servings_per_package > 0),
    servings_per_package_approximate INTEGER NOT NULL CHECK (servings_per_package_approximate IN (0, 1)),
    daily_value_reference TEXT,
    unreadable_fields TEXT NOT NULL,
    CHECK ((serving_amount IS NULL) = (serving_unit IS NULL)),
    CHECK (servings_per_package IS NOT NULL OR servings_per_package_approximate = 0)
);

CREATE INDEX IF NOT EXISTS product_label_product_idx ON product_label (product_id);

CREATE TABLE IF NOT EXISTS nutrition_panel (
    id INTEGER PRIMARY KEY,
    label_id INTEGER NOT NULL REFERENCES product_label (id),
    basis TEXT NOT NULL CHECK (basis IN ('per_serving', 'per_100_g', 'per_100_ml')),
    preparation TEXT
);

CREATE TABLE IF NOT EXISTS nutrient_reading (
    panel_id INTEGER NOT NULL REFERENCES nutrition_panel (id),
    position INTEGER NOT NULL CHECK (position > 0),
    code TEXT NOT NULL,
    other_name TEXT,
    amount REAL CHECK (amount >= 0),
    unit TEXT CHECK (unit IN ('kcal', 'kJ', 'g', 'mg', 'µg', 'IU')),
    qualifier TEXT NOT NULL CHECK (qualifier IN ('=', '<', '<=', '~')),
    daily_value_percent REAL CHECK (daily_value_percent >= 0),
    PRIMARY KEY (panel_id, position),
    CHECK ((amount IS NULL) = (unit IS NULL)),
    CHECK (amount IS NOT NULL OR daily_value_percent IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS label_draft (
    id TEXT PRIMARY KEY,
    file_id TEXT NOT NULL,
    file_name TEXT,
    label_json TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'approved', 'cancelled')),
    label_id INTEGER REFERENCES product_label (id),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    CHECK ((status = 'approved') = (label_id IS NOT NULL))
);
