CREATE TABLE IF NOT EXISTS meal_type (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);

INSERT INTO meal_type (id, name) VALUES
    ('preentreno', 'Preentreno'),
    ('desayuno', 'Desayuno'),
    ('almuerzo', 'Almuerzo'),
    ('merienda', 'Merienda'),
    ('cena', 'Cena')
ON CONFLICT DO NOTHING;

CREATE TABLE IF NOT EXISTS meal_plan_document (
    sha256 TEXT PRIMARY KEY CHECK (length(sha256) = 64),
    filename TEXT NOT NULL,
    pdf BLOB NOT NULL
);

CREATE TABLE IF NOT EXISTS meal_plan_version (
    id INTEGER PRIMARY KEY,
    plan_number INTEGER NOT NULL CHECK (plan_number > 0),
    revision INTEGER NOT NULL CHECK (revision > 0),
    document_sha256 TEXT NOT NULL UNIQUE REFERENCES meal_plan_document (sha256),
    imported_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    objective TEXT,
    objective_kcal_min INTEGER CHECK (objective_kcal_min > 0),
    objective_kcal_max INTEGER CHECK (objective_kcal_max >= objective_kcal_min),
    daily_requirement_text TEXT,
    goal_source_page INTEGER CHECK (goal_source_page > 0),
    UNIQUE (plan_number, revision),
    CHECK ((objective_kcal_min IS NULL) = (objective_kcal_max IS NULL))
);

CREATE TABLE IF NOT EXISTS meal_plan_meal (
    id INTEGER PRIMARY KEY,
    version_id INTEGER NOT NULL REFERENCES meal_plan_version (id),
    position INTEGER NOT NULL CHECK (position > 0),
    meal_type_id TEXT NOT NULL REFERENCES meal_type (id),
    time TEXT CHECK (time GLOB '[0-2][0-9]:[0-5][0-9]' AND time < '24:00'),
    end_time TEXT CHECK (end_time IS NULL OR (
        end_time GLOB '[0-2][0-9]:[0-5][0-9]' AND end_time < '24:00'
        AND time IS NOT NULL AND end_time > time
    )),
    time_source_page INTEGER CHECK (time_source_page > 0),
    declared_kcal REAL CHECK (declared_kcal >= 0),
    declared_kcal_source_page INTEGER CHECK (declared_kcal_source_page > 0),
    UNIQUE (version_id, position),
    CHECK ((time IS NULL) = (time_source_page IS NULL)),
    CHECK ((declared_kcal IS NULL) = (declared_kcal_source_page IS NULL))
);

CREATE TABLE IF NOT EXISTS meal_plan_portion (
    meal_id INTEGER NOT NULL REFERENCES meal_plan_meal (id),
    group_id TEXT NOT NULL REFERENCES portion_group (id),
    quantity REAL CHECK (quantity >= 0),
    source_page INTEGER NOT NULL CHECK (source_page > 0),
    PRIMARY KEY (meal_id, group_id)
);

CREATE TABLE IF NOT EXISTS meal_plan_menu_option (
    meal_id INTEGER NOT NULL REFERENCES meal_plan_meal (id),
    position INTEGER NOT NULL CHECK (position > 0),
    label TEXT,
    menu_text TEXT NOT NULL,
    source_page INTEGER NOT NULL CHECK (source_page > 0),
    PRIMARY KEY (meal_id, position)
);

CREATE TABLE IF NOT EXISTS meal_plan_daily_energy_target (
    version_id INTEGER NOT NULL REFERENCES meal_plan_version (id),
    position INTEGER NOT NULL CHECK (position > 0),
    scenario TEXT NOT NULL,
    intake_kcal INTEGER NOT NULL CHECK (intake_kcal > 0),
    expenditure_kcal INTEGER CHECK (expenditure_kcal > 0),
    source_page INTEGER NOT NULL CHECK (source_page > 0),
    PRIMARY KEY (version_id, position)
);

CREATE TABLE IF NOT EXISTS meal_plan_extraction_issue (
    version_id INTEGER NOT NULL REFERENCES meal_plan_version (id),
    position INTEGER NOT NULL CHECK (position > 0),
    meal_position INTEGER,
    field TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ilegible', 'ambiguo')),
    detail TEXT NOT NULL,
    source_page INTEGER NOT NULL CHECK (source_page > 0),
    affects_calculation INTEGER NOT NULL CHECK (affects_calculation IN (0, 1)),
    PRIMARY KEY (version_id, position),
    FOREIGN KEY (version_id, meal_position) REFERENCES meal_plan_meal (version_id, position)
);

DROP VIEW IF EXISTS meal_plan_meal_energy;
CREATE VIEW meal_plan_meal_energy AS
SELECT
    meal.id AS meal_id,
    SUM(target.quantity * profile.kcal) AS calculated_kcal,
    COUNT(target.group_id) - COUNT(target.quantity) AS free_group_count
FROM meal_plan_meal meal
LEFT JOIN meal_plan_portion target ON target.meal_id = meal.id
LEFT JOIN portion_group profile ON profile.id = target.group_id
GROUP BY meal.id;
