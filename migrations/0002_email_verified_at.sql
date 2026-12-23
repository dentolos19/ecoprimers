-- When the user last proved they own `email`, with Google sign-in or a password reset link. Empty until then.
ALTER TABLE users ADD COLUMN email_verified_at VARCHAR;
