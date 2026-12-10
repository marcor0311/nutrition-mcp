CREATE TABLE IF NOT EXISTS recipe (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    preview_sha256 TEXT NOT NULL UNIQUE CHECK (length(preview_sha256) = 64),
    draft_json TEXT NOT NULL CHECK (json_valid(draft_json)),
    ingredients_json TEXT NOT NULL CHECK (json_valid(ingredients_json)),
    created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);
