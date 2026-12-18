# I cannot sign because my signature or signing authenticator is missing
Keywords: cannot sign, signing refused, no signature, add my signature, signature image, draw signature, upload signature, set up authenticator, signing authenticator, My Signature, chữ ký, chu ky

## When this applies
Signing is refused, on the web or on the phone, with a message that the person has no signature image or no signing authenticator.

## What MediLab does by itself
Nothing: signing stays refused until the person adds what is missing. A refusal for another reason, such as a result without a value, comes before any code is asked.

## Ways out
1. **Set up the signing authenticator.** On **My Signature**, opened from the user menu, add the QR code to an authenticator app such as Google Authenticator or Microsoft Authenticator and enter a good code; the first setup asks for the sign-in password. Who: the person themselves. Consequence: signing is confirmed with its codes; sign-in does not change. Needs first: **My Signature** is shown only to users who are a laboratory person.
2. **Add your signature.** On **My Signature** on the web, or in Medilab Mobile's menu, draw it or upload a PNG or JPEG of at most 1 MiB. Who: the person themselves. Consequence: it prints on every document they sign afterwards, without drawing it again. Needs first: the signing authenticator, since setting the signature needs a signing confirmation.

## Not allowed
- Nobody else, an administrator included, sets, replaces or sees a person's signature image; an administrator can only remove it.
- The authenticator's secret is never shown again.

## Who decides
The person themselves.

Source: docs/specs/signatures.md §The person's signature, §Signing authenticator; docs/functional/shared.md §SH-04
