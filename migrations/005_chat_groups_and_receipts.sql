-- Group pictures, the family-wide chat marker and expense receipts.
ALTER TABLE chat_channels ADD COLUMN IF NOT EXISTS image_url VARCHAR;
ALTER TABLE chat_channels ADD COLUMN IF NOT EXISTS is_default BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE expenses ADD COLUMN IF NOT EXISTS receipt_url VARCHAR;
UPDATE chat_channels SET is_default = TRUE
    WHERE id IN (SELECT MIN(id) FROM chat_channels WHERE name = 'Family' AND NOT is_direct GROUP BY space_id)
    AND space_id NOT IN (SELECT space_id FROM chat_channels WHERE is_default);
