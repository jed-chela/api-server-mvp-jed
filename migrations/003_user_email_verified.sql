-- Login requires a verified email. Accounts that already exist are treated as
-- verified (the default when the column is added); new accounts start unverified.
ALTER TABLE users ADD COLUMN IF NOT EXISTS email_verified BOOLEAN NOT NULL DEFAULT TRUE;
ALTER TABLE users ALTER COLUMN email_verified SET DEFAULT FALSE;
