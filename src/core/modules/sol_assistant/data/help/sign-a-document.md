# How do I sign a document?
Keywords: sign, signing, approve, signature, signature image, authenticator, authenticator code, confirmation, confirmation window, cannot sign, ký, ký duyệt, phê duyệt, chữ ký, mã xác thực
Signing is how you approve a document. For you it is one click of a button: your stored signature image is applied, and you never draw it again.

**Before you can sign:**

1. Keep your handwritten signature in your account, drawn on the screen or uploaded. Only you set it. A person without one cannot sign.
2. Set up an authenticator app for signing. It is used for signing only and does not change how you sign in.

**Signing:**

1. Open the document, for example from the signing task in your to-do list.
2. Choose to sign. Signing needs a deliberate action; opening the document is not enough.
3. Enter the current code from your authenticator app.

A good code lets you sign again on the same browser or phone for a few minutes, 10 by default, without another code.

**The Lab Head signing a test report.** While digital signing is on, the Lab Head's signature on a test report asks for no code: the PDF goes straight to VNPT SmartCA. A code is asked only when VNPT SmartCA fails, and the report is then issued with the Lab Head's signature in MediLab, without a digital signature.

**When signing is refused.** Signing is refused without a signature image, without a signing authenticator or without a current code. Anything else that blocks the signature, such as a result without a value, is refused before the code is asked.

**What is recorded.** Each signature records you, your role and level, the time, the document version signed and a copy of your signature image. Printed documents show the image each signature copied when it was given, so replacing your signature image later leaves documents you signed before unchanged. A signature never changes once given, not even by an administrator.

**After signing.** From the first signature the document is read-only for everyone, administrators included.

The assistant never signs for you. Asked to sign, it opens the document's signing dialog, where you sign yourself.

Source: docs/functional/shared.md, docs/business/approval-and-signing-chain.md, docs/specs/signatures.md
