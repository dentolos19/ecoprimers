# 0007. Stamp Sessions and Email Reset Links

- Status: Accepted
- Date: 2026-12-23

## Context

A session was a signed cookie holding only a user ID, so it stayed valid after a password change, and anyone who knew `SECRET_KEY` could sign in as anyone. Passwords were reset by answering a security code that every profile page showed. Google sign-in joined an existing account by email address, although nobody had checked who created that account.

## Decision

- [`lib/accounts.py`](../../src/lib/accounts.py) puts a stamp in the session next to the user ID: an HMAC over the ID, password hash, email address, and `email_verified_at`. `current_user()` rejects a session whose stamp no longer matches. Sessions still need no table.
- A password reset emails a signed link that carries the same stamp and expires in an hour. Using it changes the password, and so the stamp, which makes it work once and ends every other session.
- `users.email_verified_at` records when a user proved they own their address, with Google or a reset link. The first Google sign-in to an unverified account removes its password, since someone else may have set it.
- The `security` column stays, unused, because dropping it would rewrite production data.

## Consequences

- The deploy that introduces stamps signs everyone out once.
- Changing a password or an email address signs out every other device.
- Resetting a password needs access to the account's mailbox. An administrator can correct a wrong address.
- `SECRET_KEY` alone no longer forges a session, because the stamp also needs the stored password hash. It must still be a random value.
