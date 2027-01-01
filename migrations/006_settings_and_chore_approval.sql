-- Saved settings and points that wait for a parent's approval.
CREATE TABLE IF NOT EXISTS family_settings (
    space_id INTEGER PRIMARY KEY REFERENCES family_spaces(id) ON DELETE CASCADE,
    children_view_finance BOOLEAN NOT NULL,
    guests_view_photos BOOLEAN NOT NULL,
    relatives_upload_photos BOOLEAN NOT NULL,
    children_complete_chores BOOLEAN NOT NULL,
    approve_points BOOLEAN NOT NULL,
    show_birthdays BOOLEAN NOT NULL,
    show_relationships BOOLEAN NOT NULL
);
CREATE TABLE IF NOT EXISTS user_settings (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    push_notifications BOOLEAN NOT NULL,
    email_notifications BOOLEAN NOT NULL,
    quiet_start VARCHAR,
    quiet_end VARCHAR,
    utc_offset_minutes INTEGER NOT NULL
);
ALTER TABLE chores ADD COLUMN IF NOT EXISTS completed_by INTEGER REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE chores ADD COLUMN IF NOT EXISTS awaiting_approval BOOLEAN NOT NULL DEFAULT FALSE;
