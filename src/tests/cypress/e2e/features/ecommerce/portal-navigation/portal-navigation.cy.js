import { emulateFocusedPage } from "../../../../support/focus";

const NAVIGATION = "ul.o_medilab_portal_navigation";
const SECTIONS = ["/orders", "/support", "/my/account", "/catalog"];

function expectLinks(hrefs) {
  cy.get(`${NAVIGATION} a`).then(($links) => {
    expect($links.toArray().map((link) => link.getAttribute("href"))).to.deep.equal(hrefs);
  });
}

describe("Portal navigation", () => {
  beforeEach(() => emulateFocusedPage(true));
  afterEach(() => emulateFocusedPage(false));

  it("applies a searchable sample filter and parameter search together, then clears them", () => {
    cy.signInAs("customer");
    cy.visit("/catalog");
    cy.get("input[name=name]").type("Coliform");
    cy.get("#catalog_sample_type option[data-parent='']").first().then(($option) => {
      const sample = $option.text();
      const sampleId = $option.val();
      cy.get("#catalog_sample_type_trigger").click();
      cy.get("#catalog_sample_type_search").should("be.visible").type(sample);
      cy.get(`.o_select_menu_menu [data-value='${sampleId}']`).should("be.visible").click();
      cy.location("search").should("eq", "");
      cy.get("form[action$='/catalog'] button[type=submit]").click();
      cy.location("search").should("include", `sample_type=${sampleId}`).and("include", "name=Coliform");
    });
    cy.get(".o_medilab_catalog_group h3").should("have.length.at.least", 1).each(($name) => {
      expect($name.text()).to.contain("Coliform");
    });
    cy.get("main a[href='/catalog']").contains("Clear the filters").click();
    cy.location("search").should("eq", "");
    cy.get("input[name=name]").should("have.value", "");
    cy.get("#catalog_group_trigger").focus().should("be.focused").type("{downarrow}");
    cy.get("#catalog_group_search").should("be.visible").type("no such group");
    cy.contains(".o_select_menu_menu", "No results").should("be.visible");
    cy.get("#catalog_group_search").type("{esc}");
    cy.get("#catalog_group_trigger").should("be.focused").and("have.attr", "aria-expanded", "false");
  });

  it("opens notification settings from the account sections on a phone", () => {
    cy.viewport(390, 844);
    cy.signInAs("customer");
    cy.visit("/my/account");
    cy.get(".o_medilab_account_tabs a").should("have.length", 4);
    cy.get(".o_medilab_account_tabs a[href='/my/settings']").click();
    cy.get("#account-language").should("be.visible");
    cy.get("#notification-preferences").should("exist");
    cy.get("#event-invoice\\.sent input[type=checkbox]").should("be.checked").and("be.disabled");
    cy.document().then((doc) => expect(doc.documentElement.scrollWidth).to.be.at.most(390));
    cy.visit("/my/notifications");
    cy.get("#notification-preferences").should("not.exist");
    cy.get("main a[href='/my/settings#notification-preferences']").click();
    cy.get("#notification-preferences").should("be.visible");
    cy.signInAs("individual");
    cy.visit("/my/account");
    cy.get(".o_medilab_account_tabs a[href='/my/contacts']").should("not.exist");
  });

  it("takes a customer to the catalog, their orders, support and their account from the header", () => {
    cy.signInAs("customer");
    cy.visit("/my");
    expectLinks(["/catalog", "/orders", "/support", "/my/account"]);
    cy.get("a.o_medilab_home_card[href='/support']").should("be.visible");

    for (const href of SECTIONS) {
      cy.get(`${NAVIGATION} a[href='${href}']`).click();
      cy.location("pathname").should("eq", href);
      cy.get(`${NAVIGATION} a.active`).should("have.attr", "href", href).and("have.attr", "aria-current", "page");
    }

    cy.get("select[name=sample_type] option[value='']").should("have.text", "All sample types");
    cy.visit("/my/account");
    cy.contains("main h3", /^Customer$/).should("not.exist");
    cy.get("main a[href='/orders']").should("exist");
  });

  it("filters My orders by status and by order number, and keeps the filters on the order page", () => {
    const rows = "main table tbody tr";
    const form = "main form[action='/orders']";
    const search = `${form} input[name=search]`;
    const filter = () => cy.get(`${form} button[type=submit]`).click();
    cy.signInAs("customer");
    cy.visit("/orders");
    cy.get("select[name=status] option[value='']").should("have.text", "All statuses");

    cy.get(`${rows} td:nth-child(3)`)
      .first()
      .invoke("text")
      .then((label) => {
        const status = label.trim();
        cy.get(`${form} select[name=status]`).select(status);
        filter();
        cy.location("search").should("include", "status=");
        cy.get(`${rows} td:nth-child(3)`).each(($cell) => expect($cell.text().trim()).to.equal(status));
      });

    cy.get(`${rows} td:first-child > a`)
      .first()
      .invoke("text")
      .then((name) => {
        cy.get(search).clear().type(name);
        filter();
        cy.get(`${rows} td:first-child > a`).each(($link) => expect($link.text()).to.include(name));
        cy.get(`${rows} td:first-child > a`).first().click();
        cy.location("search").should("include", "search=");
        cy.get("main a:has(i[data-icon='arrow_back'])").click();
        cy.location("pathname").should("eq", "/orders");
        cy.get(search).should("have.value", name);
      });

    cy.get(search).clear().type("no order has this text");
    filter();
    cy.contains("main p", "No orders match these filters.").find("a").click();
    cy.location("search").should("eq", "");
    cy.get(rows).should("not.have.length", 0);
  });

  it("gives a customer an overview of their documents beside their details on the portal home", () => {
    cy.signInAs("customer");
    cy.visit("/my");
    cy.get(".o_portal_doc_spinner").should("not.exist");
    cy.get("#medilab_home_actions .o_medilab_home_action, #medilab_home_no_action").should("exist");
    cy.get("#medilab_home_actions .o_medilab_home_action:visible a.btn").each(($button) => {
      expect($button.find("i.oi[data-icon]"), "action icon").to.have.length(1);
    });
    cy.get("a.o_medilab_home_figure").then(($figures) => {
      const pages = $figures.toArray().map((figure) => figure.getAttribute("href"));
      expect(pages).to.deep.equal(["/orders", "/my/test-reports", "/my/invoices", "/support"]);
    });
    cy.get("a.o_medilab_home_figure[href='/orders'] .o_medilab_home_figure_value").invoke("text").should("match", /^\s*\d+\s*$/);
    cy.get("a.o_medilab_home_card[href='/my/security']").should("not.exist");
    cy.get("#medilab_home_orders tbody tr").should("have.length.within", 1, 5).first().find(".badge").should("be.visible");
    cy.get("#medilab_home_orders tbody tr")
      .first()
      .find("td:first-child > a")
      .invoke("attr", "href")
      .then((href) => {
        cy.contains("section a", "View all").click();
        cy.location("pathname").should("eq", "/orders");
        cy.get(`main table tbody tr td:first-child > a[href^='${href}']`).should("exist");
      });
    cy.visit("/my");
    cy.get(".o_medilab_portal_home a.list-group-item[href='/my/security']").click();
    cy.location("pathname").should("eq", "/my/security");
  });

  it("takes a subcontractor to the dispatches from the header and the portal home", () => {
    cy.signInAs("subcontractor");
    cy.visit("/my");
    expectLinks(["/my/dispatches", "/my/account"]);
    cy.get("a.o_medilab_home_card:not(.o_medilab_home_figure)").should("not.exist");
    cy.get("a.o_medilab_home_figure")
      .then((figures) => [...figures].map((figure) => figure.getAttribute("href")))
      .should("deep.equal", ["/my/dispatches", "/my/dispatches?status=sent", "/my/dispatches?status=due", "/my/dispatches?status=overdue"]);
    cy.get(".o_medilab_home_awaiting, .o_medilab_home_due, .o_medilab_home_rejected").should("have.length", 3);
    // Each dispatch awaiting receipt, if the demo data has one, posts Confirm Receipt with the CSRF token.
    cy.get(".o_medilab_home_awaiting").then((section) => {
      for (const form of section.find("form").toArray()) {
        expect(form.getAttribute("action")).to.match(/^\/my\/dispatches\/\d+\/receive$/);
        expect(Cypress.$(form).find("input[name=csrf_token]").val()).to.not.be.empty;
        expect(Cypress.$(form).find("button.btn-success .oi[data-icon=check]")).to.have.length(1);
      }
    });
    cy.get("a.o_medilab_home_figure[href='/my/dispatches?status=sent']").click();
    cy.location("search").should("eq", "?status=sent");
    cy.get("main select[name=status]").should("have.value", "sent");
    cy.get(`${NAVIGATION} a[href='/my/dispatches']`).click();
    cy.location("pathname").should("eq", "/my/dispatches");
    cy.get(`${NAVIGATION} a.active`).should("have.attr", "href", "/my/dispatches");
    cy.get("main select[name=status]").find("option").should("have.length", 5);
    // Each figure opens a list of exactly the dispatches it counts.
    cy.visit("/my");
    cy.get("a.o_medilab_home_figure").then((figures) => {
      for (const figure of figures.toArray()) {
        const count = Number(Cypress.$(figure).find(".o_medilab_home_figure_value").text().trim());
        cy.visit(figure.getAttribute("href"));
        cy.get("main tbody tr").should("have.length", count);
      }
    });
  });

  it("shows a visitor only the catalog link, and only in the catalog", () => {
    cy.visit("/catalog");
    expectLinks(["/catalog"]);
    cy.visit("/verify");
    cy.get(NAVIGATION).should("not.exist");
  });
});
