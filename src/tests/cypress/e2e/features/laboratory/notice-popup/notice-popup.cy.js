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
  let notificationType;
  const tasks = [];

  beforeEach(() => {
    refAs(ADMIN, "sol_demo.demo_person_tester")
      .then(({ id }) => callAs(ADMIN, "medilab.person", "read", [[id], ["user_id"]]))
      .then(([person]) => {
        tester = { person: person.id, user: person.user_id[0] };
        return callAs(ADMIN, "res.users", "read", [[tester.user], ["notification_type"]]);
      })
      .then(([user]) => {
        notificationType = user.notification_type;
        return callAs(ADMIN, "res.users", "write", [[tester.user], { notification_type: "inbox" }]);
      });
  });

  afterEach(() => {
    if (tasks.length) callAs(ADMIN, "medilab.task", "action_cancel", [tasks.splice(0)]);
    if (notificationType) callAs(ADMIN, "res.users", "write", [[tester.user], { notification_type: notificationType }]);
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
          { name, type_id: general, assignee_id: tester.person, deadline },
        ]).then((id) => tasks.push(id));
      });
      cy.contains(NOTICE, name).should("be.visible");
      cy.get(COUNTER).should("have.text", String(before + 1));
    });
    cy.window().its("notReloaded").should("equal", true);
  });
});
