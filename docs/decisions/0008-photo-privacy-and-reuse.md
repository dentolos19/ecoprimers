# 0008. Remove Photo Metadata and Accept a Photo Once

- Status: Accepted
- Date: 2026-12-23

## Context

Phones write the place and time into every photo. Those photos were stored as sent, shown to every member, and passed to the AI provider. The same photo could also earn a task's points every day, on every similar task, and for every member who had a copy.

The Worker must not decode or encode images while it uses the backported Pillow (see [0002](0002-pillow-upload-parser-backports.md)), so saving a clean copy with Pillow was not an option.

## Decision

- [`lib/metadata.py`](../../src/lib/metadata.py) removes metadata by copying the blocks of a PNG or JPEG that affect its picture and leaving out the others. For a JPEG it writes back only the rotation. `storage.read_image()` applies it to every upload.
- The transaction that rewards a task takes its ID from a hash of the photo. IDs are unique, so the database refuses a second reward for the same photo, even when two requests finish together. This needs no new column.

## Consequences

- Photos uploaded before this change keep their metadata, and photos that earned points before it can earn points once more.
- Only an identical photo is refused. One that was cropped or saved again counts as new, and the AI check is still the main test.
- Deleting the transaction in the admin pages lets its photo earn points again.
- GIF comments stay, since phones do not take GIF photos.
