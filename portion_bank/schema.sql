CREATE TABLE IF NOT EXISTS catalog_source (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    title TEXT NOT NULL,
    version TEXT NOT NULL,
    filename TEXT NOT NULL,
    author TEXT NOT NULL,
    basis TEXT NOT NULL,
    sha256 TEXT NOT NULL CHECK (length(sha256) = 64),
    page_count INTEGER NOT NULL CHECK (page_count > 0),
    serving_note TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS portion_group (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kcal INTEGER NOT NULL CHECK (kcal >= 0),
    carbs_g REAL CHECK (carbs_g >= 0),
    protein_g REAL CHECK (protein_g >= 0),
    fat_g REAL CHECK (fat_g >= 0),
    note TEXT,
    source_page INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS section (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    group_id TEXT REFERENCES portion_group (id),
    source_page INTEGER NOT NULL,
    note TEXT
);

CREATE TABLE IF NOT EXISTS portion (
    id INTEGER PRIMARY KEY,
    section_id TEXT NOT NULL REFERENCES section (id),
    name TEXT NOT NULL,
    measurement TEXT,
    raw_quantity REAL CHECK (raw_quantity > 0),
    raw_unit TEXT CHECK (raw_unit IN ('g', 'ml')),
    cooked_quantity REAL CHECK (cooked_quantity > 0),
    cooked_unit TEXT CHECK (cooked_unit IN ('g', 'ml')),
    equivalent_group_id TEXT REFERENCES portion_group (id),
    equivalent_portions REAL CHECK (equivalent_portions > 0),
    stated_kcal INTEGER CHECK (stated_kcal >= 0),
    kcal_approximate INTEGER CHECK (kcal_approximate IN (0, 1)),
    volume_ml REAL CHECK (volume_ml > 0),
    volume_oz REAL CHECK (volume_oz > 0),
    CHECK ((raw_quantity IS NULL) = (raw_unit IS NULL)),
    CHECK ((cooked_quantity IS NULL) = (cooked_unit IS NULL)),
    CHECK ((equivalent_group_id IS NULL) = (equivalent_portions IS NULL)),
    CHECK ((stated_kcal IS NULL) = (kcal_approximate IS NULL))
);

CREATE TABLE IF NOT EXISTS exchange_node (
    id TEXT PRIMARY KEY,
    cycle INTEGER NOT NULL CHECK (cycle > 0),
    label TEXT NOT NULL,
    source_page INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS exchange_part (
    node_id TEXT NOT NULL REFERENCES exchange_node (id),
    group_id TEXT NOT NULL REFERENCES portion_group (id),
    portions REAL NOT NULL CHECK (portions > 0),
    PRIMARY KEY (node_id, group_id)
);

CREATE TABLE IF NOT EXISTS exchange_edge (
    from_id TEXT NOT NULL REFERENCES exchange_node (id),
    to_id TEXT NOT NULL REFERENCES exchange_node (id),
    PRIMARY KEY (from_id, to_id),
    CHECK (from_id <> to_id)
);

CREATE VIEW IF NOT EXISTS exchange_node_energy AS
SELECT exchange_node.id, SUM(exchange_part.portions * portion_group.kcal) AS kcal
FROM exchange_node
JOIN exchange_part ON exchange_part.node_id = exchange_node.id
JOIN portion_group ON portion_group.id = exchange_part.group_id
GROUP BY exchange_node.id;
