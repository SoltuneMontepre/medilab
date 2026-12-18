# I lost a computer that syncs my laboratory folders
Keywords: lost computer, stolen computer, lost laptop, revoke a computer, revoke device, Medilab Sync, device key, sign in on another computer, thiết bị đăng nhập, thiet bi dang nhap, khóa API, khoa API, thư mục phòng thí nghiệm, thu muc phong thi nghiem, quản trị viên, quan tri vien

## When this applies
A tester lost a computer signed in to Medilab Sync, with laboratory folders bound on it.

## What MediLab does by itself
Nothing: the computer's key does not expire and stays valid until the computer signs out or is revoked. The person's password was never stored on it.

## Ways out
1. **Revoke the lost computer.** Who: the tester, for their own computer, or an administrator, for any computer, in the back office (**Devices**, under the **Documents** menu). Consequence: its key stops at once, it can no longer upload, download or list folders, and the revoking is recorded in the audit trail; the person's folder memberships and other computers and phones keep working. Needs first: nothing.
2. **Work on another computer.** Sign in to Medilab Sync on another authorized computer and bind the folders there; the sample folders the person is a member of are bound by themselves in its home folder. Who: tester. Consequence: syncing goes on from that computer. Needs first: the laboratory files permission.

## Not allowed
- A revoked installation signing in again: revoking is final. The computer gets back in only as a new installation of Medilab Sync.

## Who decides
The tester revokes their own computer; an administrator may revoke any computer.

Source: docs/functional/business-flows.md §SF-11-E2; docs/functional/business-flows.md §SF-11-A2; docs/functional/laboratory_module/features/admin.md §5. Laboratory files; docs/functional/laboratory_module/overview.md §Laboratory files; docs/functional/laboratory_module/applications/medilab-sync.md §Folders; docs/specs/laboratory-files.md §Computers; docs/specs/laboratory-files.md §Back office
