# Signatures

Stories: SH-04, US-SD05

## Goal

A person keeps their handwritten signature in their account once. Signing a document stays one click, and the printed documents show the signature images of the people who signed them. A code from the person's signing authenticator confirms their signatures: the web asks for it right after they log in, and otherwise at most once per confirmation window, a working day by default. Within an open window, the signed-in browser or phone signs without a code; outside one, someone using a signed-in computer or phone left unattended cannot sign in that person's name.

## Design

### The person's signature

- A person's signature image is kept on their `medilab.person` as an attachment (`signature_attachment_id`). They draw it in a signature box, or upload a PNG or JPEG of it, at most 1 MiB, on the web's **My Signature** page, opened from the user menu, or in Medilab Mobile's menu. **My Signature** is shown in the web user menu only to users who are a laboratory person (`medilab.person`). MediLab refuses images with too many pixels before decoding them, turns photographs upright from their orientation metadata, shrinks oversized images and stores the signature as a PNG.
- Only the person sets or replaces their own signature, and doing so needs a signing confirmation like a signature does, so they set up their signing authenticator first. Nobody else, an administrator included, sets, replaces or sees it on the screen or as an attachment; an administrator can only remove it, for example when the person leaves. Every change is an audit entry on the person, without the image.
- A person without a signature image cannot sign: signing is refused with a message that tells them to add it first, on the web and on the phone.

### Signing authenticator

- Signing is confirmed with codes from an authenticator app such as Google Authenticator or Microsoft Authenticator, with a secret used only for signing (`signing_totp_secret` on the person). It is not a sign-in factor: the web asks for a code after login only to open the session's confirmation window, and the person may skip it ([Signing code at login](#signing-code-at-login)); Medilab Mobile and Medilab Sync sign in without it. Odoo's own two-factor authentication at sign-in stays each person's choice. Codes are checked with the time-based algorithm of Odoo's `auth_totp`, which `sol_laboratory` depends on.
- The person sets the authenticator up on **My Signature**: MediLab makes a new secret, shows it as a QR code and as text, and keeps it once the person enters a good code from their app. Setting it up for the first time, or after an administrator resets it, asks for the person's sign-in password; setting it up again to replace a current secret needs a confirmation with the current one. Closing **My Signature** discards an unfinished secret. The secret is never shown again, never sent to the phone and never read by anyone, an administrator included.
- A person without a signing authenticator cannot sign: signing is refused with a message that tells them to set it up on **My Signature**.
- A person who lost their phone has an administrator reset their signing authenticator from the person's form, which closes their open confirmation windows, clears the last accepted code step and writes an audit entry; they then set it up again before signing.

### Signing confirmation

- Signing needs a confirmation: a current code of the person's signing authenticator whose 30-second step is newer than the last accepted step (`signing_totp_last_counter` on the person), so a used code cannot be replayed. A good code opens a confirmation window of `sol_laboratory.signing_confirmation_hours` hours, 12 by default so that it lasts a working day, from 1 to 24. Within it, the person signs again on the same web session or the same phone without another code; on another browser or phone they give a code again. The web keeps the window in the session; a phone keeps it on its `medilab.laboratory.device` (`signing_confirmed_until`); signing without either, such as from a script, keeps it on the person (`signing_confirmed_until`). Signing out, revoking the phone, resetting or replacing the authenticator and the window's end close it.
- Every way of signing needs an open window: the **Sign**, **Approve** and **Send for Approval** buttons of documents with an approval chain open a code step when the window is closed, such as after the person skipped the code at login or the window ended, and the phone's sign routes refuse until the phone gives a code. Rejecting and withdrawing a signature need only the deliberate action they need now.
- Wrong codes are counted on the person (`signing_code_failures`): after 5 in a row, codes are refused for 15 minutes (`signing_codes_refused_until`). Confirming without a code asks for one and is not counted. A good code, a wrong code and the refusal are audit entries on the person, without the code.

### Signing code at login

- Once a web login is done, by password, passkey or Odoo's own two-factor step, which comes first when the person has it, a person with a signing authenticator whose browser session has no open confirmation window sees the **Signing Code** step (`/web/login/signing`) before the app. It says that a code lets them sign for the rest of the working day without being asked again.
- A good code opens the session's confirmation window and continues to where the login was going, an address of MediLab only. **Skip** continues there without opening a window; the person works as usual and their first signature asks for the code.
- A wrong code shows why and stays on the step. Codes entered here count toward the refusal and are audit entries as codes entered at signing are; while codes are refused, the step says so and **Skip** still continues.
- People without a signing authenticator, customers and users who are not a laboratory person among them, never see the step. A login whose session already has an open window, such as logging in again in the same browser, continues without it.

### What a signature keeps

- Giving a signature copies the signer's current signature image to the `medilab.signature` record (`signature_attachment_id`). The copy belongs to the signature: it never changes, also when the person later replaces or removes their image, and prints wherever that signature prints.
- A rejection keeps no image.

### Printing signatures

- Test reports and handover records are the printed documents that show signature images. Each prints, for each signature that stands, the signature's image with the signer's name, level and time, never the person's current image.
- A document prints only the signatures it holds when it is printed. A test report's PDF is prepared and reviewed before its own levels sign, so their signatures are stamped on the reviewed PDF after the last level signs, as [Test reports](test-reports.md#report-signatures) specifies; the approvals of its results are already given and print in the PDF itself.
- A handover record prints the customer's handwritten signature and the signature of the sample delivery staff member who took the samples. The record's `received_by_id` gives that signature when the customer signs: the person signed in on the phone must be that staff member, with a signature image and an open confirmation window, and the record keeps a copy of their image (`staff_signature_attachment_id`).

### Document types of this feature

The person's own signature is part of their profile and needs no permission; a person reads and replaces only their own. Copies of signature images (`signature_attachment_id` on `medilab.signature`, and `signature_attachment_id` and `staff_signature_attachment_id` on `medilab.handover.record`) are read only with the document the signature belongs to.

## Acceptance criteria

- A person draws or uploads their signature once, and it prints on every document they sign afterwards without drawing it again.
- A person without a signature image, or without a signing authenticator, is refused when they sign and told what to do.
- After a web login, a person with a signing authenticator and no open window is asked for a signing code; after a good code they reach where the login was going and sign for the configured hours, 12 by default, without another code.
- **Skip** at login reaches the app without opening a window, and the first signature asks for the code.
- A wrong code at login stays on the step and counts toward the refusal; while codes are refused, the step says so and **Skip** still lets the person in.
- A customer, or a user without a signing authenticator, logs in without the step. A person with Odoo's two-factor authentication gives Odoo's code first, then the signing code.
- When the window is closed, signing asks for an authenticator code once; further signatures on the same session or phone within the configured hours need none. Another browser or phone asks again.
- Five wrong codes in a row refuse codes for 15 minutes.
- Replacing a signature image leaves the images printed on documents signed before unchanged.
- An administrator cannot set, replace or see a person's signature image; they can remove it and reset the signing authenticator.
- An issued test report prints the images of the approvers of its results and of its own signers.
- A signed handover record prints the customer's signature and the receiving staff member's signature.

## Related documents

- [Shared technical features](../functional/shared.md#sh-04-signatures-and-digital-signing)
- [Approval and signing chain](../business/approval-and-signing-chain.md)
- [Test reports](test-reports.md)
- [Digital signing](digital-signing.md)
- [Medilab Mobile](medilab-mobile.md)
- [Settings](settings.md)
- [Audit trail](audit-trail.md)
- [Database diagram](../infrastructure/database/laboratory/laboratory.prisma)
