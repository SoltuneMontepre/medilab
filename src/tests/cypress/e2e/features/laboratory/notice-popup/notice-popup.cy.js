import { callAs, randomId, refAs } from "../../../../support/odoo";

const ADMIN = "demo.administrator";
const DAY = 24 * 3600 * 1000;
const COUNTER = ".o-mail-MessagingMenuInDropdown-counter";
const NOTICE = ".o-mail-NotificationItem";
const INBOX_TAB = '.o-mail-MessagingMenu-tab.active[data-id="notification"]';

// The number the messaging menu of the menu bar shows, 0 without one.
function counter() {
  return cy.get("body").then(($body) => Number($body.find(COUNTER).text().trim() || 0));
}

describe("Notice pop-up", () => {
  let tester;
  const tasks = [];

  beforeEach(() => {
    refAs(ADMIN, "sol_demo.demo_person_tester").then(({ id }) => {
      tester = id;
    });
  });

  afterEach(() => {
    if (tasks.length) callAs(ADMIN, "medilab.task", "action_cancel", [tasks.splice(0)]);
  });

  it("TC-F865-1 puts the tester on notifications in the application without changing a preference", () => {
    cy.signInAs("tester");
    cy.visit("/odoo");
    cy.get("button.o_user_menu").click();
    cy.get('.dropdown-item[data-menu="preferences"]').click();
    cy.get('.modal .o_field_widget[name="notification_type"] input[data-value="inbox"]').should("be.checked");
  });

  it("TC-F864-1 shows a task assigned to the tester in their open inbox and raises its counter without a reload", () => {
    const name = `Calibrate the balance ${randomId()}`;
    cy.signInAs("tester");
    cy.visit("/odoo/discuss?active_id=discuss.tab_notification");
    cy.get(INBOX_TAB).should("be.visible");
    cy.window().then((win) => (win.notReloaded = true));
    counter().then((before) => {
      refAs(ADMIN, "sol_laboratory.task_type_general").then(({ id: general }) => {
        const deadline = new Date(Date.now() + DAY).toISOString().slice(0, 19).replace("T", " ");
        return callAs(ADMIN, "medilab.task", "create", [
          { name, type_id: general, assignee_id: tester, deadline },
        ]).then((id) => tasks.push(id));
      });
      cy.contains(NOTICE, name).should("be.visible");
      cy.get(COUNTER).should("have.text", String(before + 1));
    });
    cy.window().its("notReloaded").should("equal", true);
  });
});
