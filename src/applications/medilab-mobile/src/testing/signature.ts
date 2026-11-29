import type { MySignature } from "../api";

/** The person's signature as MediLab answers it: kept, with an authenticator, and this phone's window open. */
export function mySignature(overrides: Partial<MySignature> = {}): MySignature {
  return {
    has_signature: true,
    has_authenticator: true,
    confirmed_until: "2026-11-29T03:10:00Z",
    image: "iVBORw0KGgo=",
    ...overrides,
  };
}

export const CONFIRMED = { status: 200, body: { confirmed_until: "2026-11-29T03:10:00Z" } };
