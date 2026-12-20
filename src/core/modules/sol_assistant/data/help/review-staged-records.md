# How do I review staged records?
Keywords: staged record, review, accept, reject, reopen, match, confirm match, clear match, suggested parameter, Rules, AI, scope line, superseded, bản ghi chờ duyệt, chấp nhận, từ chối, đối chiếu, dòng phạm vi công nhận
A staged record (bản ghi chờ duyệt) is master data a collection run proposes: an accreditation certificate, testing field, testing method, sample type, test parameter, way of testing or scope line. It stays to review until you accept or reject it, or a later run supersedes it.

The list opens with the records to review in three groups. **Needs your input**: the last accept was refused, or a scope line is not complete. **Matches to confirm**: a suggested match waits. **Ready to accept**: the rest, which you can select and accept together. Each row says what accepting does, such as `Create new` or `Update "Petrol"`, and why it is not ready.

1. **Check the match.** A record proposes to create, link or update. A certificate matches by number and a method by standard code. A field, sample type or parameter matches by name as a suggestion with how similar it is; confirm or clear it.
2. **Complete scope lines.** Each line shows its row of the list beside it. Its suggested parameters are marked **Rules** or **AI**, with why. Confirm, change or remove them, and pick the sample types, unit and department, for one line or many. A line needs at least one parameter and one sample type.
3. **Edit** values if needed; the source's values are kept beside yours.
4. **Accept.** Accepting follows the catalog's rules and first accepts what the record needs, such as a way's parameter and method. A missing value, such as a department, is asked once. A record the catalog refuses stays to review with its message. Accepting an update changes only the fields that differ.
5. **Reject** with an optional reason. It is not staged again while the source is unchanged, and can be reopened.

You can accept or reject many at once. An accepted record shows its origin.

Source: docs/functional/onboarding_module/features/admin.md
