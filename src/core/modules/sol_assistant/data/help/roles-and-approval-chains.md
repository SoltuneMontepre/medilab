# How do I set up roles, permissions and approval chains?
Keywords: role, permission, role grant, temporary role, backup signer, approval chain, approval level, signing order, extra permission, vai trò, vai trò có hạn, quyền, chuỗi phê duyệt, cấp phê duyệt, người ký dự phòng, phân quyền, quản trị viên
Permissions and roles:

- A permission is an action on a document type: read, create, edit, archive, delete, sign, invoice or deliver. Each covers every record, only those of the person's department, or only those of the person's team.
- A role is a set of permissions. The administrator assigns roles to people and can give a person extra permissions directly, which add to those of their roles.
- A role can be given until a date, such as to a backup signer while no holder of an approval chain's top level is available. It is removed when that date ends, and both changes are recorded in the audit trail.
- A person without a permission, through a role or directly, cannot take the action and does not see it.
- Roles are never archived. To remove one, take it off people, approval levels and task types, then delete it.

Approval chains:

- Each document type has one chain for signing it and one for change requests on it.
- A chain has levels signed in order. Each level names the role that signs it, whether the signer must belong to the department that did the work, and whether it can reject. Two levels cannot share a position.
- A person signs at most one level of a document version. The only exception is a head of department approving a result they entered.
- A document keeps the chain levels it had when its signing process started. A changed chain applies only to signing processes started afterwards. Changing or removing a level documents sign at archives it, and the chain gets a new level with the new values.
- A chain can be deleted only when none of its levels has been signed.

Source: docs/functional/laboratory_module/features/admin.md
