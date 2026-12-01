import { randomId } from "./odoo";

const API = "/medilab/api/v1";
const phoneLogins = new Map();

// A phone of the person signed in as Medilab Mobile signs it in, as a new installation. Yields its device key.
export function signedInPhone(login) {
  return cy
    .env(["demoPassword"])
    .then(({ demoPassword }) =>
      cy.request("POST", `${API}/sign-in`, {
        login,
        password: demoPassword,
        client_uid: randomId(),
        name: `Pixel ${Date.now()}`,
        platform: "android",
      }),
    )
    .its("body.key")
    .then((key) => {
      phoneLogins.set(key, login);
      return key;
    });
}

// Calls a route of Medilab Mobile with the phone's key, yielding the answer whatever its status.
export function onPhone(key, method, path, body, headers = {}) {
  return cy.request({
    method,
    url: `${API}${path}`,
    headers: { Authorization: `Bearer ${key}`, ...headers },
    body,
    failOnStatusCode: false,
  });
}

// Opens the signed-in phone's signing window with the current code of the demo authenticator.
export function confirmSigningOnPhone(key) {
  return cy.task("signingCode", { login: phoneLogins.get(key) || "" }, { log: false }).then((code) =>
    onPhone(key, "POST", "/signing-confirmation", { code }).its("status").should("eq", 200),
  );
}
