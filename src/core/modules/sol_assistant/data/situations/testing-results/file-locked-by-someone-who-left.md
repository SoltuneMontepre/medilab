# A file stays locked by someone who left
Keywords: file locked, locked by someone who left, abandoned lock, release a lock, cannot upload locked file, lock holder gone, File Locks, khóa tệp phòng thí nghiệm, khoa tep phong thi nghiem, tệp phòng thí nghiệm, tep phong thi nghiem, quản trị viên, quan tri vien

## When this applies
A working, result or uncategorized file that is not an Office document is locked by a person who has left, so nobody else can save it. Raw-data files and Office documents are never locked.

## What MediLab does by itself
- Uploading the file is refused, before any byte is sent, with the name of the lock's holder and until when it holds.
- The holder losing folder membership or the laboratory files permission does not release the lock.
- The file, in its list and form, shows who holds its lock and until when.

## Ways out
1. **Release the abandoned lock.** In **File Locks**, under the **Documents** menu, release the lock someone left. Who: administrator who administers folders and sees the folder's sample. Consequence: others can upload the file again; the release is recorded in the audit trail naming the administrator, and a lock already past its expiry is recorded as expired instead. Needs first: nothing.

## Not allowed
- Uploading, restoring or saving online over a lock someone else holds, whoever stores it and with whatever rights.
- Releasing someone else's lock anywhere but the back office.

## Who decides
An administrator who administers folders.

Source: docs/functional/business-flows.md §SF-11-E1; docs/functional/laboratory_module/features/admin.md §5. Laboratory files; docs/functional/laboratory_module/overview.md §Laboratory files; docs/specs/laboratory-files.md §File locks; docs/specs/laboratory-files.md §Back office
