import { callAs, refAs } from "../../../../support/odoo";
import { step } from "../../../../support/steps";
import { confirmedRequest } from "../../../flows/wf-01-order-to-test-request/setup";
import { clearBackup } from "../backup-signers/setup";

const ADMIN = "demo.administrator";
// The groups of the needs-handling list, in the order the board shows them.
const GROUPS = ["decisions", "overrun", "at_risk", "overdue", "unavailable", "bottleneck", "unrouted", "unassigned"];

const day = (days) => new Date(Date.now() + days * 86400000).toISOString().slice(0, 10);

// A confirmed order, lead by default, whose expected return date the customer agreed to move to two days ago, so it
// is overdue.
function overdueOrder(parameters = ["sol_demo.demo_test_parameter_lead"]) {
  return confirmedRequest({
    customer: "sol_demo.demo_customer_green_farm",
    samples: [
      {
        name: `Nước sinh hoạt ${Date.now()}`,
        sampleType: "sol_demo.demo_sample_type_domestic_water",
        tests: parameters.map((parameter) => ({ parameter })),
      },
    ],
    returnDate: day(30),
  }).then((request) =>
    callAs(ADMIN, "medilab.committed.date.change", "create", [
      { request_id: request.id, new_date: day(-2), confirmation: "The customer agreed by phone." },
    ]).then(() => callAs(ADMIN, "medilab.test.request", "read", [[request.id], ["code"]]).then(([read]) => read.code)),
  );
}

function openBoard(role) {
  cy.signInAs(role);
  cy.visit("/odoo/tasks");
  // The board reads the whole laboratory at once, which takes longer than a form.
  return cy.get(".o_ops_board .o_ops_kpi_strip, .o_ops_board .o_ops_body_personal", { timeout: 30000 });
}

function groupKeys() {
  return cy.get(".o_ops_group").then(($groups) => [...$groups].map((group) => group.dataset.group));
}

function figure(name) {
  return cy.get(".o_ops_kpi_cell").filter(`:contains("${name}")`);
}

// The active orders and their open tests that the Active Orders figure shows.
const activeCounts = ($cell) => ({
  orders: Number($cell.find(".o_ops_kpi_value").text()),
  openTests: Number.parseInt($cell.find(".o_ops_kpi_sub").text(), 10),
});

describe("Operations board", () => {
  let overdueCode;
  beforeEach(() => overdueOrder().then((code) => (overdueCode = code)));

  it("TC-F1106-1 shows the Lab Head the figures, the tabs and one grouped list, the machines past their end in view", () => {
    step("The Lab Head opens the operations board");
    openBoard("lab_head");
    cy.get(".o_ops_kpi_cell").should("have.length", 4);
    cy.get(".o_ops_cc_tabs [role=tab]").should("have.length", 4).first().should("have.attr", "aria-selected", "true");

    step("The list groups what needs handling, most pressing first, at most three items a group");
    groupKeys().then((keys) => {
      expect(keys, "groups in their order").to.deep.equal(GROUPS.filter((key) => keys.includes(key)));
      expect(keys).to.include.members(["decisions", "overrun", "overdue"]);
    });
    cy.get(".o_ops_group").each(($group) => expect($group.find(".o_ops_handling_row").length).to.be.within(1, 3));
    cy.get('[data-group="overrun"] .o_ops_handling_row').should(($rows) =>
      expect($rows.last()[0].getBoundingClientRect().bottom, "machines past their end").to.be.at.most(Cypress.config("viewportHeight")),
    );

    step("The department workload, the machine capacity and the orders are tabs beside the list");
    cy.get(".o_ops_cc_tabs [role=tab]").eq(1).click().should("have.attr", "aria-selected", "true");
    cy.get(".o_ops_dept_table tbody tr").should("have.length.at.least", 2);
    cy.get(".o_ops_group").should("not.exist");
    cy.get(".o_ops_cc_tabs [role=tab]").eq(2).click();
    cy.get(".o_ops_capacity_table tbody tr").should("have.length.at.least", 2);
    cy.get(".o_ops_cc_tabs [role=tab]").eq(3).click();
    cy.get(".o_ops_orders_table").should("contain", overdueCode);
  });

  it("TC-F1106-2 shows only the overdue orders while their figure is selected, and the whole list again after", () => {
    openBoard("lab_head");
    groupKeys().then((all) => {
      figure("Overdue Orders").click().should("have.attr", "aria-pressed", "true");
      groupKeys().should("deep.equal", ["overdue"]);
      figure("Overdue Orders")
        .find(".o_ops_kpi_value")
        .invoke("text")
        .then((count) => cy.get('[data-group="overdue"] .o_ops_handling_row').should("have.length", Number(count)));
      cy.get('[data-group="overdue"]').should("contain", overdueCode);

      figure("Overdue Orders").click().should("have.attr", "aria-pressed", "false");
      groupKeys().should("deep.equal", all);
    });
  });

  it("TC-F1106-3 shows a scheduling decision on one line and its moves in the details when reviewed", () => {
    openBoard("lab_head");
    cy.get('[data-group="decisions"] .o_ops_handling_row')
      .filter(':contains("Review Proposal")')
      .first()
      .within(() => {
        cy.get(".o_ops_handling_detail")
          .invoke("text")
          .should("match", /tests? moves?/);
        cy.contains("button", "Review Proposal").click();
      });
    cy.get(".o_ops_drawer .o_ops_move").should("have.length.at.least", 1);
    cy.get(".o_ops_drawer_foot").contains("button", "Open proposal").should("be.visible");
  });

  it("TC-F1106-4 groups a head of department's board the same way and keeps a tester's day", () => {
    openBoard("head_of_chemistry");
    cy.get(".o_ops_cc_select").should("not.exist");
    cy.get(".o_ops_cc_tabs [role=tab]").should("have.length", 4);
    groupKeys().should("include.members", ["overrun", "overdue"]);
    figure("Overdue Orders").click();
    cy.get('[data-group="overdue"]').should("contain", overdueCode);

    openBoard("tester");
    cy.get(".o_ops_body_personal").should("be.visible");
    cy.get(".o_ops_cc_tabs, .o_ops_kpi_strip").should("not.exist");
  });

  it("TC-F1117-1 counts only the chosen department's active orders and open tests, as that department's head does", () => {
    // An order with a Chemistry and a Microbiology test: each department's figure leaves out the other's test.
    overdueOrder(["sol_demo.demo_test_parameter_lead", "sol_demo.demo_test_parameter_e_coli"]);
    for (const [head, department] of [
      ["head_of_chemistry", "sol_demo.demo_hr_department_chemistry"],
      ["head_of_microbiology", "sol_demo.demo_hr_department_microbiology"],
    ]) {
      refAs("demo.lab_head", department)
        .then(({ id }) => callAs("demo.lab_head", "hr.department", "read", [[id], ["name"]]))
        .then(([{ name }]) => {
          step(`The head of ${name} reads the Active Orders figure`);
          openBoard(head);
          figure("Active Orders").then(($own) => {
            const own = activeCounts($own);
            step(`The Lab Head chooses ${name} and reads the same figure`);
            openBoard("lab_head");
            cy.get(".o_ops_cc_select").select(name);
            figure("Active Orders").should(($cell) => expect(activeCounts($cell)).to.deep.equal(own));
          });
        });
    }
  });

  it("TC-F1106-5 shows the Lab Head each figure's label and note in full on a phone", () => {
    cy.viewport(360, 780);
    openBoard("lab_head");
    cy.get(".o_ops_kpi_cell").should("have.length", 4);
    cy.get(".o_ops_kpi_label, .o_ops_kpi_sub").each(($text) => {
      expect($text[0].scrollWidth, `"${$text.text()}" in full`).to.be.at.most($text[0].clientWidth);
    });
    cy.get(".o_ops_kpi_strip").should(($strip) => expect($strip[0].scrollWidth, "the figures fit").to.be.at.most($strip[0].clientWidth));
  });
});

describe("Tasks app of someone without a board", () => {
  it("TC-F1125-1 opens the person's tasks from the app, and each other menu on its own list", () => {
    // The deputy head of Chemistry, once the head's role they held until a date has ended.
    clearBackup();
    cy.signInAs("backup_signer");
    cy.visit("/odoo");
    cy.get(`.ml_navbar_apps_btn`).click();
    cy.get(`.ml_apps_grid [data-menu-xmlid="sol_laboratory.menu_tasks_root"]`).click();
    cy.location("pathname").should("eq", "/odoo/my-tasks");
    for (const [path, title] of [
      ["department-queue", "Department Queue"],
      ["all-tasks", "All Tasks"],
    ]) {
      cy.visit(`/odoo/${path}`);
      cy.get(".o_list_renderer").should("be.visible");
      // The list stays: nothing replaces it once its records are read.
      cy.wait(2000);
      cy.location("pathname").should("eq", `/odoo/${path}`);
      cy.get(".o_control_panel .o_last_breadcrumb_item, .o_control_panel .o_breadcrumb").should("contain.text", title);
    }
  });
});
