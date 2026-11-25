import { call } from "../../../../support/odoo";

describe("Staff screens on phones and tablets", () => {
  beforeEach(() => cy.signInAs("sample_delivery_staff"));

  it("selects a task, switches layouts and opens the sample from its card", () => {
    cy.viewport(430, 932);
    const domain = [
      ["is_mine", "=", true],
      ["status", "in", ["assigned", "in_progress"]],
      ["document_model", "=", "medilab.sample"],
    ];
    call("medilab.task", "search_read", [domain], { fields: ["name", "document_id"], limit: 1 }).then(([task]) => {
      expect(task, "a pending sample task").to.exist;
      cy.visit("/odoo/my-tasks");
      const cards = ".o_list_renderer .o_ml_record_cards";
      cy.get(cards).should("be.visible").and(($table) => {
        expect($table[0].scrollWidth).to.be.at.most($table[0].parentElement.clientWidth + 1);
      });
      cy.contains(cards + " td[name=name]", task.name).closest("tr").find("input[type=checkbox]").check();
      cy.get(".o_selection_container").should("be.visible");
      cy.contains(cards + " td[name=name]", task.name).closest("tr").find("input[type=checkbox]").uncheck();
      cy.get(".o_ml_layout_toggle").click();
      cy.get(".o_list_table thead").should("be.visible");
      cy.get(".o_ml_layout_toggle").click();
      cy.contains(cards + " td[name=name]", task.name).click();
      call("medilab.sample", "read", [[task.document_id], ["code"]]).then(([sample]) => {
        cy.contains(".o_form_view h1", sample.code).should("be.visible");
      });
    });
  });

  it("keeps a fitting tablet table and adapts when its viewport narrows", () => {
    cy.viewport(768, 1024);
    cy.visit("/odoo/task-types");
    cy.get(".o_list_table thead").should("be.visible");
    cy.viewport(390, 844);
    cy.get(".o_ml_record_cards").should("be.visible");
    cy.viewport(1440, 900);
    cy.get(".o_list_table thead").should("be.visible");
    cy.get(".o_ml_layout_toggle").should("not.be.visible");
  });

  it("keeps the scan label above the input on a narrow phone", () => {
    cy.viewport(360, 780);
    cy.visit("/odoo/action-sol_laboratory.action_medilab_sample_scan");
    cy.get(".modal input[placeholder='PTN.26.01.0001']").should(($input) => {
      const input = $input[0];
      expect(input.labels[0].getBoundingClientRect().bottom).to.be.at.most(input.getBoundingClientRect().top + 1);
    });
    cy.get(".modal-footer button[name=action_confirm]").should("be.visible");
  });
});
