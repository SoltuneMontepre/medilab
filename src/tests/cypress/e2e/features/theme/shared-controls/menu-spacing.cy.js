import { emulateFocusedPage } from "../../../../support/focus";

function expectInset(menuSelector, itemSelector) {
  cy.get(menuSelector).should("be.visible");
  cy.get(itemSelector).first().should(($item) => {
    const item = $item[0].getBoundingClientRect();
    const container = $item[0].closest(menuSelector);
    const menu = container.getBoundingClientRect();
    const scale = menu.width / container.offsetWidth;
    expect((item.left - menu.left) / scale, "left menu gutter").to.be.at.least(7.5);
    expect((menu.right - item.right) / scale, "right menu gutter").to.be.at.least(7.5);
  });
}

describe("Control alignment and menu spacing", () => {
  beforeEach(() => emulateFocusedPage(true));
  afterEach(() => emulateFocusedPage(false));

  it("centres select text and leaves room around the notification icon", () => {
    cy.viewport(1087, 747);
    cy.signInAs("customer");
    cy.visit("/catalog");
    cy.get("#catalog_sample_type_trigger").should(($button) => {
      const button = $button[0];
      const bounds = button.getBoundingClientRect();
      const range = button.ownerDocument.createRange();
      range.selectNodeContents(button.querySelector("#catalog_sample_type_value"));
      const text = range.getBoundingClientRect();
      expect(text.top + text.height / 2, "selected text centre").to.be.closeTo(bounds.top + bounds.height / 2, 1);
      const caret = button.querySelector(".o_select_menu_caret").getBoundingClientRect();
      expect((bounds.right - caret.right) / (bounds.width / button.offsetWidth), "caret inset").to.be.at.least(10);
    });
    cy.get(".o_medilab_notification_bell > a").should(($button) => {
      const button = $button[0].getBoundingClientRect();
      const icon = $button[0].querySelector(".oi").getBoundingClientRect();
      const scale = button.width / $button[0].offsetWidth;
      expect(button.width / scale, "bell hit area width").to.be.at.least(39.5);
      expect(button.height / scale, "bell hit area height").to.be.at.least(39.5);
      expect((icon.left - button.left) / scale, "left icon inset").to.be.at.least(10);
      expect((button.right - icon.right) / scale, "right icon inset").to.be.at.least(10);
      expect(icon.top + icon.height / 2, "icon centre").to.be.closeTo(button.top + button.height / 2, 1);
    });
  });

  for (const width of [1087, 390]) {
    it(`insets catalog choices at ${width}px without nesting another input frame`, () => {
      cy.viewport(width, 844);
      cy.signInAs("customer");
      cy.visit("/catalog");
      cy.get("#catalog_sample_type_trigger").click();
      expectInset(".o_select_menu_menu", ".o_select_menu_menu .o_select_menu_item");
      cy.get("#catalog_sample_type_search").should("have.css", "border-top-width", "0px").and("have.css", "box-shadow", "none");
    });
  }

  it("insets tax autocomplete choices", () => {
    cy.signInAs("administrator");
    cy.openRecord("sol_demo.demo_parameter_price_lead");
    cy.get(".o_field_widget[name=tax_id] input").click().type("{downarrow}");
    expectInset(".o-autocomplete--dropdown-menu", ".o-autocomplete--dropdown-menu .dropdown-item");
  });

  it("keeps the sort checkmark and text inside the highlighted row", () => {
    cy.signInAs("administrator");
    cy.visit("/odoo/parameter-prices");
    cy.get(".o_ml_list_sort_toggle").click();
    expectInset(".o_ml_list_sort_menu", ".o_ml_list_sort_menu .o_ml_list_sort_item");
    cy.get(".o_ml_list_sort_item.selected").should(($item) => {
      const item = $item[0], bounds = item.getBoundingClientRect();
      const before = item.ownerDocument.defaultView.getComputedStyle(item, "::before");
      const inset = (Number.parseFloat(before.left) || 0) + (Number.parseFloat(before.marginLeft) || 0);
      expect(before.content, "selection marker exists").not.to.be.oneOf(["none", "normal"]);
      expect(inset, "selection marker inside highlight").to.be.at.least(7.5);
      const label = item.querySelector(".o_ml_list_sort_item_label").getBoundingClientRect();
      expect((label.left - bounds.left) / (bounds.width / item.offsetWidth), "space between checkmark and label").to.be.at.least(inset + (Number.parseFloat(before.width) || 14) + 6);
    });
  });
});
