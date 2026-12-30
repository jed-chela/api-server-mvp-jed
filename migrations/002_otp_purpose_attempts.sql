-- OTP codes are bound to one flow and limited to a few guesses.
ALTER TABLE otp_codes ADD COLUMN IF NOT EXISTS purpose VARCHAR;
ALTER TABLE otp_codes ADD COLUMN IF NOT EXISTS attempts INTEGER NOT NULL DEFAULT 0;
