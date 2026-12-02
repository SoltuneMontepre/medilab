import { callAs, randomId, refAs } from "../../../../support/odoo";

const ADMIN = "demo.administrator";
const DAY = 24 * 3600 * 1000;

// A task an administrator assigns to the tester by hand, due the given number of days from now.
function testerTask(name, days) {
  return refAs(ADMIN, "sol_demo.demo_person_tester").then(({ id: tester }) =>
    refAs(ADMIN, "sol_laboratory.task_type_general").then(({ id: general }) => {
      const deadline = new Date(Date.now() + days * DAY).toISOString().slice(0, 19).replace("T", " ");
      return callAs(ADMIN, "medilab.task", "create", [{ name, type_id: general, assignee_id: tester, deadline }]);
    }),
  );
}

function deadlineCell(name) {
  return cy.contains(".o_data_row", name).find('.o_data_cell[name="deadline"] .o_field_widget > div');
}

describe("Task deadlines", () => {
  const tasks = [];
  afterEach(() => {
    if (tasks.length) callAs(ADMIN, "medilab.task", "action_cancel", [tasks.splice(0)]);
  });

  it("TC-F845-1 shows how soon each task is due in My Tasks and marks an overdue one red", () => {
    const overdue = `Calibrate the balance ${randomId()}`;
    const upcoming = `Order pipette tips ${randomId()}`;
    testerTask(overdue, -2).then((id) => tasks.push(id));
    testerTask(upcoming, 3).then((id) => tasks.push(id));

    cy.signInAs("tester");
    cy.visit("/odoo/my-tasks", { onBeforeLoad: (win) => cy.spy(win.console, "warn").as("warn") });
    deadlineCell(overdue).should("have.class", "text-danger").and("not.contain.text", ":");
    deadlineCell(upcoming).should("not.have.class", "text-danger").and("not.have.class", "text-warning").and("not.contain.text", ":");
    cy.get("@warn").should("not.have.been.calledWithMatch", /Missing widget/);
  });
});
