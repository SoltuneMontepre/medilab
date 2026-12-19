const SWITCHER = "li.o_medilab_language_switcher";
const ACCOUNT_LANGUAGE = "form[action='/my/language']:has(select[name=lang])";

function switchFromHeader(language) {
  cy.get(`${SWITCHER} > a`).click();
  cy.get(`${SWITCHER} .dropdown-menu button`).contains(language).click();
}

function saveInSettings(code) {
  cy.visit("/my/settings");
  cy.get(`${ACCOUNT_LANGUAGE} select[name=lang]`).select(code);
  cy.get(`${ACCOUNT_LANGUAGE} button[type=submit]`).click();
  cy.location("pathname").should("match", /^\/(?:vi\/)?my\/settings$/);
}

describe("Portal language", () => {
  it("lets a customer switch the language from the header and keeps it on their profile", () => {
    cy.signInAs("customer");
    saveInSettings("en_US");

    cy.visit("/orders");
    cy.get(`${SWITCHER} > a`).should("contain.text", "English");
    switchFromHeader("Tiếng Việt");
    cy.location("pathname").should("match", /^\/(?:vi\/)?orders$/);
    cy.get(`${SWITCHER} > a`).should("contain.text", "Tiếng Việt");

    cy.visit("/my/settings");
    cy.get(`${ACCOUNT_LANGUAGE} select[name=lang]`).should("have.value", "vi_VN");

    saveInSettings("en_US");
    cy.get(`${SWITCHER} > a`).should("contain.text", "English");
  });

  it("shows the portal in the language of the customer who signs in, whatever the sign-in page was read in", () => {
    cy.signInAs("individual");
    saveInSettings("vi_VN");
    cy.clearAllCookies();

    cy.visit("/web/login");
    cy.getCookie("frontend_lang").its("value").should("eq", "en_US");
    cy.env(["demoPassword"], { log: false }).then(({ demoPassword }) => {
      cy.get("input[name=login]").type("demo.individual");
      cy.get("input[name=password]").type(`${demoPassword}{enter}`, { log: false });
    });
    cy.location("pathname").should("not.contain", "/web/login");

    cy.visit("/my");
    cy.get("html").should("have.attr", "lang", "vi-VN");
    cy.get(`${SWITCHER} > a`).should("contain.text", "Tiếng Việt");
    cy.getCookie("frontend_lang").its("value").should("eq", "vi_VN");
  });

  it("lets a visitor switch the catalog's language", () => {
    cy.visit("/catalog");
    switchFromHeader("Tiếng Việt");
    cy.location("pathname").should("match", /\/catalog$/);
    cy.get(`${SWITCHER} > a`).should("contain.text", "Tiếng Việt");
  });
});
