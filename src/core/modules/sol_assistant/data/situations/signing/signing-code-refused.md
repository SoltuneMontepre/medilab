# My signing code is refused, or I lost my authenticator
Keywords: signing code refused, wrong code, code not accepted, authenticator code, codes refused for 15 minutes, lost phone, new phone, reset authenticator, signing authenticator, signing confirmation, Google Authenticator, Microsoft Authenticator, My Signature, chữ ký, chu ky

## When this applies
Signing, or the **Signing Code** step after a web login, asks for a code from the person's signing authenticator, and the code is refused, codes are refused for a while, or the phone holding the authenticator is lost.

## What MediLab does by itself
- A code is accepted only when it is current and newer than the last accepted one, so a code already used is refused.
- After 5 wrong codes in a row, codes are refused for 15 minutes. Good codes, wrong codes and the refusal are audit entries on the person, without the code.
- A good code opens a confirmation window, 12 hours by default, on the same browser or phone; another browser or phone asks for a code again.
- While codes are refused, the **Signing Code** step after login says so, and **Skip** still lets the person in.

## Ways out
1. **Enter a new code.** Who: the signer. Consequence: a current code newer than the last accepted one confirms the signature. Needs first: nothing.
2. **Wait for the refusal to end.** Who: the signer. Consequence: codes are accepted again after 15 minutes. Needs first: nothing.
3. **Reset a lost authenticator.** An administrator resets the signing authenticator from the person's form. Who: an administrator. Consequence: the person's open confirmation windows close and an audit entry is written; the person sets the authenticator up again on **My Signature**, which asks for their sign-in password, before signing. Needs first: nothing.

## Not allowed
- Nobody reads the signing secret, an administrator included; it is never shown again and never sent to the phone.
- The signing authenticator is not a sign-in factor: the **Signing Code** step after a web login may be skipped, and Medilab Mobile and Medilab Sync sign in without it.

## Who decides
The signer, or an administrator for a reset.

Source: docs/specs/signatures.md §Signing authenticator, §Signing confirmation, §Signing code at login; docs/functional/shared.md §SH-04
