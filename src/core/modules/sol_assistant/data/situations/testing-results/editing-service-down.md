# Online editing is unavailable
Keywords: online editing down, editing service unavailable, Edit Online not working, ONLYOFFICE down, changes not saved, phiên chỉnh sửa trực tuyến, phien chinh sua truc tuyen, tệp phòng thí nghiệm, tep phong thi nghiem, tài liệu, tai lieu

## When this applies
The editing service that opens Office result and working files in the browser does not answer, so opening a file online is refused. Medilab Sync says so at once, and shows an error with Retry when the editor does not answer within a minute.

## What MediLab does by itself
- Syncing, downloads, version history and restoring keep working.
- In the **Documents** menu, a click on a row of the Files list still opens the file's form with its versions and editing sessions.
- On a result's form, a Word, Excel, PowerPoint or PDF file that would open read-only in the viewer comes from its own address instead: the browser shows a PDF and downloads an Office file.
- An open editing session does not stop uploads of its file, but its later save becomes a conflict.
- While changes made in the editor are not confirmed, the editor page says they are not saved to MediLab and to save in the editor before closing it.

## Ways out
1. **Work in your desktop program.** Edit the file in its own program on the computer. Who: tester. Consequence: Medilab Sync uploads the saved versions as usual. Needs first: the file's folder bound in Medilab Sync.
2. **Browse and download in the back office.** Who: a member of the file's folder. Consequence: every version stays downloadable. Needs first: nothing.
3. **Retry later.** Open the file with **Edit Online** again. Who: a person who may write the file. Consequence: opening checks access again and opens or joins a session. Needs first: the editing service answers.

## Not allowed
- Opening a raw-data file in the online editor, at any time.
- Uploading, locking, unlocking or restoring in the back office: these go through Medilab Sync.

## Who decides
The tester chooses how to keep working.

Source: docs/functional/business-flows.md §WF-04-E6; docs/functional/laboratory_module/overview.md §Laboratory files; docs/functional/laboratory_module/applications/medilab-sync.md §Conflicts, history and editing; docs/specs/laboratory-files.md §Back office; docs/specs/laboratory-files.md §Viewing a file; docs/specs/laboratory-files.md §Browser page and session behavior; docs/specs/laboratory-files.md §The editing service; docs/specs/laboratory-files.md §Opening and joining; docs/decisions/laboratory-files-architecture.md §Availability and licensing
