import { emulateFocusedPage } from "../../../../support/focus";

const INPUT_STYLES = ["fontFamily", "fontSize", "fontWeight", "lineHeight", "borderTopColor", "borderTopWidth", "borderRadius", "paddingTop", "paddingLeft", "minHeight"];
const BUTTON_STYLES = ["fontFamily", "fontSize", "fontWeight", "lineHeight", "borderRadius", "paddingTop", "paddingLeft", "minHeight", "color", "backgroundColor"];
const TAB_STYLES = ["fontFamily", "fontSize", "fontWeight", "lineHeight", "color", "borderBottomColor", "borderBottomWidth"];

function styles(selector, properties) {
  return cy.get(selector).should("be.visible").then(($element) => {
    const computed = $element[0].ownerDocument.defaultView.getComputedStyle($element[0]);
    return Object.fromEntries(properties.map((property) => [property, computed[property]]));
  });
}

function expectStyles(selector, properties, alias) {
  cy.get(alias).then((expected) => {
    cy.get(selector).should(($element) => {
      const computed = $element[0].ownerDocument.defaultView.getComputedStyle($element[0]);
      const actual = Object.fromEntries(properties.map((property) => [property, computed[property]]));
      expect(actual, selector).to.deep.equal(expected);
    });
  });
}

function expectPageFits() {
  cy.get("main").should("be.visible");
  cy.contains("body", "A css error occurred").should("not.exist");
  cy.document().should((document) => {
    expect(document.documentElement.scrollWidth, "page width").to.be.at.most(document.defaultView.innerWidth);
  });
}

describe("Shared portal and back-office controls", () => {
  beforeEach(() => emulateFocusedPage(true));
  afterEach(() => emulateFocusedPage(false));

  it("shares control states and keeps searchable menus free of nested borders", () => {
    const field = ".o_form_view .o_field_widget[name=street] input";
    cy.signInAs("administrator");
    cy.openRecord("sol_demo.demo_customer_an_phu");
    styles(field, INPUT_STYLES).as("staffInput");
    // Sample the final focus state rather than an animation frame.
    cy.get(field).invoke("css", "transition", "none").click().should("be.focused");
    styles(field, ["borderTopColor", "boxShadow"]).as("staffFocus");
    cy.get(field).invoke("prop", "disabled", true);
    styles(field, ["color", "backgroundColor", "borderTopColor", "opacity"]).as("staffDisabled");
    cy.get(field).invoke("prop", "disabled", false).blur();
    cy.get(field).closest(".o_field_widget").invoke("addClass", "o_field_invalid");
    styles(field, ["borderTopColor", "backgroundColor"]).as("staffInvalid");
    cy.get(field).closest(".o_field_widget").invoke("removeClass", "o_field_invalid");
    styles(".o_statusbar_buttons button[name=action_invite_to_portal]", BUTTON_STYLES).as("staffButton");
    styles(".o_notebook_headers .nav-link.active", TAB_STYLES).as("staffTab");
    cy.get(field).invoke("attr", "id").then((id) => {
      styles(`.o_form_view label[for='${id}']`, ["fontSize", "fontWeight", "color", "letterSpacing"]).as("staffLabel");
    });

    cy.signInAs("customer");
    cy.visit("/my/account");
    expectStyles("#o_street", INPUT_STYLES, "@staffInput");
    cy.get("@staffFocus").then((expected) => {
      cy.get("#o_street").invoke("css", "transition", "none").click().should("be.focused").should(($input) => {
        const computed = $input[0].ownerDocument.defaultView.getComputedStyle($input[0]);
        expect({ borderTopColor: computed.borderTopColor, boxShadow: computed.boxShadow }).to.deep.equal(expected);
      });
    });
    cy.get("#o_street").invoke("prop", "disabled", true);
    expectStyles("#o_street", ["color", "backgroundColor", "borderTopColor", "opacity"], "@staffDisabled");
    cy.get("#o_street").invoke("prop", "disabled", false).blur().invoke("addClass", "is-invalid");
    expectStyles("#o_street", ["borderTopColor", "backgroundColor"], "@staffInvalid");
    cy.get("#o_street").invoke("removeClass", "is-invalid");
    expectStyles(".o_medilab_account_tabs .nav-link.active", TAB_STYLES, "@staffTab");
    expectStyles("label[for=o_street]", ["fontSize", "fontWeight", "color", "letterSpacing"], "@staffLabel");
    cy.get(".o_medilab_account_tabs a[href='/my/settings']").click();
    expectStyles("#account-security .btn-secondary", BUTTON_STYLES, "@staffButton");
    cy.visit("/catalog");
    cy.get("#catalog_sample_type_trigger").click();
    cy.get("#catalog_sample_type_search").should("be.visible").should(($input) => {
      const computed = $input[0].ownerDocument.defaultView.getComputedStyle($input[0]);
      expect(computed.borderTopWidth, "no second input frame").to.equal("0px");
      expect(computed.boxShadow, "no nested focus ring").to.equal("none");
    });
    cy.get("#catalog_sample_type_trigger").should(($trigger) => {
      const win = $trigger[0].ownerDocument.defaultView;
      expect(win.getComputedStyle($trigger[0]).backgroundImage, "no second caret image").to.equal("none");
      expect(win.getComputedStyle($trigger[0], "::after").content, "no Bootstrap caret beside the Odoo caret").to.equal("none");
      expect($trigger.find(".o_select_menu_caret")).to.have.length(1);
    });
  });

  for (const width of [1440, 390]) {
    it(`keeps customer and subcontractor pages usable at ${width}px`, () => {
      cy.viewport(width, 900);
      cy.signInAs("customer");
      for (const url of ["/my", "/catalog", "/cart", "/orders", "/support", "/support/new", "/my/account", "/my/addresses", "/my/contacts", "/my/settings", "/my/notifications"]) {
        cy.visit(url);
        expectPageFits();
      }
      cy.signInAs("subcontractor");
      for (const url of ["/my", "/my/dispatches", "/my/account", "/my/settings", "/my/notifications"]) {
        cy.visit(url);
        expectPageFits();
      }
    });
  }
});
