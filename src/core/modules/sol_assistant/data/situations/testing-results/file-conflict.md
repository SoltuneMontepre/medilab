# Two people changed the same file and it is in conflict
Keywords: file conflict, conflict version, two people changed the same file, upload conflict, Keep local file, Use server version, Medilab Sync, online editing conflict, tệp phòng thí nghiệm, tep phong thi nghiem, phiên bản tệp, phien ban tep, phiên chỉnh sửa trực tuyến, phien chinh sua truc tuyen

## When this applies
Two testers changed the same file starting from one version, so the second upload was made from a version that is no longer the current one. An online editing session also saves a conflict once the file changed under it, such as when someone uploads the file while the session is open.

## What MediLab does by itself
- The second upload is kept as a conflict version and the current version stays; it is never written over the current one.
- Both versions stay in the file's history and are traceable.
- Medilab Sync shows the file in conflict on its Status tab and counts it among the conflicts.
- Once an online session's save is a conflict, every later save of that session is one too.

## Ways out
1. **Use server version.** In Medilab Sync, backs up the local file and downloads the current version; then save the changes again. Who: the tester whose upload became the conflict. Consequence: both versions stay on the server. Needs first: confirming the dialog, which says what will change.
2. **Keep local file.** In Medilab Sync, keeps the computer's file and hides the conflict. Who: the tester whose upload became the conflict. Consequence: both versions stay on the server. Needs first: nothing.

## Not allowed
- Signing a conflict version: it is never current.
- Changing or deleting any version, its hash or its size.

## Who decides
The tester whose upload became the conflict chooses which file to keep.

Source: docs/functional/business-flows.md §WF-04-E4; docs/functional/laboratory_module/features/tester.md §5. Laboratory files; docs/functional/laboratory_module/overview.md §Laboratory files; docs/functional/laboratory_module/applications/medilab-sync.md §Conflicts, history and editing; docs/functional/laboratory_module/applications/medilab-sync.md §Syncing; docs/specs/laboratory-files.md §Storing a version; docs/specs/laboratory-files.md §Opening and joining; docs/specs/laboratory-files.md §Saving; docs/specs/laboratory-files.md §Signing versions
