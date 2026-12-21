# Someone else is editing the document I need
Keywords: document locked, locked by someone, someone is editing, cannot save, read-only document, who is editing, tell me when free, stuck lock, release lock, Document Locks, operation running, khóa chứng từ, khoa chung tu

## When this applies
Another user is editing a document, or a long operation such as signing it or recording a report's delivery runs on it, and holds its lock.

## What MediLab does by itself
- The form is read-only, and a banner shows who is editing and since when. Header buttons that change something are hidden; printing and downloading stay.
- The lock is released when its holder saves, discards, leaves the document or signs out. A lock left inactive expires after the inactivity period, 15 minutes by default, so a closed browser does not block the document.
- An open form reloads when the lock is taken or released, so the banner appears or disappears without reloading.
- A second start of a long operation while the first runs is refused at once.

## Ways out
1. **Ask to be told.** Use the banner's button to be told when the document is free. Who: the person waiting. Consequence: one notification, through their notification preferences, when the lock is released or expires. Needs first: nothing.
2. **Release a stuck lock.** Who: an administrator with the permission to release document locks, on the **Document Locks** screen under Jobs. Consequence: the lock ends, and the release is written in the document's audit trail. Needs first: nothing.

## Not allowed
- Saving a document another user holds the lock on is refused.
- An operation is refused while another user holds an editing lock.
- Two users never change the same document at the same time.

## Who decides
The lock's holder releases it by saving, discarding, leaving or signing out. An administrator releases a stuck one.

Source: docs/functional/shared.md §SH-06; docs/specs/document-locking.md §Locks, §Lockable documents, §In the form, §Watchers, §Long operations, §Stuck locks
