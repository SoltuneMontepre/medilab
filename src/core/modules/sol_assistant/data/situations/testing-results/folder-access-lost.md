# Medilab Sync says I lost access to a folder
Keywords: lost access, removed from folder, no longer a member, files paused, Stop syncing, add a member, thư mục phòng thí nghiệm, thu muc phong thi nghiem, thành viên thư mục, thanh vien thu muc, thư mục của mẫu, thu muc cua mau

## When this applies
A person lost a folder's membership, or no longer sees its sample, while the folder is bound on their computer.

## What MediLab does by itself
- Their uploads to the folder stop at once.
- Medilab Sync keeps the folder listed with a line saying access was lost; its pending files are paused, not deleted or failed, and nothing on the computer is removed.
- A sample folder whose sample is no longer the person's leaves the list by itself, keeping its files on the computer.

## Ways out
1. **Add the person back.** Who: the folder's owner, or an administrator. Consequence: the paused files continue without binding again. Needs first: the person holds the laboratory files permission.
2. **Get the testing task.** For a sample folder: claiming or being assigned a testing task of the sample makes the person a member of its raw-data and result folders. Who: the tester by claiming, or the head of department by assigning. Consequence: the folders are bound again. Needs first: authorization for the test's parameter.
3. **Stop syncing.** Removes the binding from this computer only. Who: the person. Consequence: the laboratory folder, its members and the local files stay. Needs first: confirming the dialog.

## Not allowed
- A member leaving a folder by themself; they can only stop syncing it.
- Removing the owner's membership.

## Who decides
The folder's owner, or an administrator, adds and removes members; giving a person a testing task of the sample also makes them a member of its raw-data and result folders.

Source: docs/functional/business-flows.md §SF-11; docs/functional/laboratory_module/features/tester.md §5. Laboratory files; docs/functional/laboratory_module/overview.md §Laboratory files; docs/functional/laboratory_module/applications/medilab-sync.md §Syncing; docs/functional/laboratory_module/applications/medilab-sync.md §Folders; docs/specs/laboratory-files.md §Members; docs/specs/laboratory-files.md §Sample folders
