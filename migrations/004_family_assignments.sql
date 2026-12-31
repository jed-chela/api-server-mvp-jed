-- Several people per chore, who paid and when, event end time, invite details.
CREATE TABLE IF NOT EXISTS chore_assignees (
    chore_id INTEGER NOT NULL REFERENCES chores(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    PRIMARY KEY (chore_id, user_id)
);
INSERT INTO chore_assignees (chore_id, user_id)
    SELECT id, assignee_id FROM chores WHERE assignee_id IS NOT NULL
    ON CONFLICT DO NOTHING;

ALTER TABLE expenses ADD COLUMN IF NOT EXISTS paid_by INTEGER REFERENCES users(id) ON DELETE SET NULL;
ALTER TABLE expenses ADD COLUMN IF NOT EXISTS expense_time VARCHAR;
ALTER TABLE events ADD COLUMN IF NOT EXISTS end_time VARCHAR;
ALTER TABLE family_invites ADD COLUMN IF NOT EXISTS display_name VARCHAR;
ALTER TABLE family_invites ADD COLUMN IF NOT EXISTS birthdate DATE;
