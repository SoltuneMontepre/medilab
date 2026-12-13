import { portalPostAs } from "../../../../support/odoo";
import { step } from "../../../../support/steps";
import { orderAt } from "../../../flows/wf-01-order-to-test-request/setup";

const BELL = ".o_medilab_notification_bell";
const BADGE = `${BELL} .o_medilab_notification_count`;
const MENU = `${BELL} .o_medilab_notification_menu`;

function openBell() {
  cy.get(`${BELL} > a`).click();
  cy.get(MENU).should("be.visible");
}

describe("Portal notification bell", () => {
  beforeEach(() => {
    // demo.customer starts with nothing unread, as after Mark all as read; claiming an order then notifies them.
    portalPostAs("demo.customer", "/my/notifications", "/my/notifications/read");
  });

  it("TC-F920-01 opens the order a new notice is about and lowers the count", () => {
    orderAt("claimed").then((order) => {
      step("The customer sees one unread notice on the bell");
      cy.signInAs("customer");
      cy.visit("/my");
      cy.get(BADGE).should("have.text", "1");

      step("Choosing it opens the order, and the bell has nothing unread");
      openBell();
      cy.get(`${MENU} a.is-unread`).should("have.length", 1).click();
      cy.location("pathname").should("eq", `/orders/${order.id}`);
      cy.get(BADGE).should("not.exist");
    });
  });

  it("TC-F920-02 marks every notice read without opening them and lists them all", () => {
    orderAt("claimed");
    cy.signInAs("customer");
    cy.visit("/orders");

    step("Mark all as read empties the badge and stays on the page");
    openBell();
    cy.get("#notification-bell-read").click();
    cy.location("pathname").should("eq", "/orders");
    cy.get(BADGE).should("not.exist");

    step("See all keeps the notices and the Unread filter is empty");
    openBell();
    cy.get("#notification-bell-all").click();
    cy.location("pathname").should("eq", "/my/notifications");
    cy.get("#portal-notifications li").should("have.length.at.least", 1);
    cy.get("#portal-notifications a.is-unread").should("not.exist");
    cy.get("main a[href='/my/notifications?filterby=unread']").click();
    cy.contains("main", "You have no unread notifications.").should("be.visible");
    cy.get("#portal-notifications").should("not.exist");
  });
});
