# Why is a document locked?
Keywords: lock, locked, document lock, being edited, someone else editing, read only, cannot edit, cannot save, signed document, release lock, khóa chứng từ, đang chỉnh sửa, chỉ đọc, không sửa được
A document can be locked for two reasons: someone else is editing it, or it has been signed.

**Someone else is editing it.** Two users cannot change the same document at the same time.

- When a user starts editing a document, it is locked for others. They can still read it but cannot save changes.
- If you try to edit it, you see who holds the lock and since when, and you can ask to be notified when it is released.
- The lock is released on save, on cancel, when the user leaves, or automatically after a period of inactivity, 15 minutes by default, so a closed browser does not block the document.
- You see a lock taken or released as it happens, without reloading.
- An administrator can release a lock that is stuck; this is audited.
- Long operations, such as sending a quotation or confirming a payment, lock the document for their duration so they cannot run twice.

**It has been signed.** From the first signature of its approval chain, a document is read-only for everyone, administrators included. A signed document cannot be edited, archived or deleted.

- Until the document's process is completed, a signer can withdraw their own signature once every later signature is withdrawn; this reopens the document for editing.
- After the process is completed, the document cannot be reopened; a change request produces a new version instead.

Source: docs/functional/shared.md
