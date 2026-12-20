import { step } from "../../../support/steps";
import { callRefused } from "../../../support/odoo";
import { outsourcedTest, sentDispatch } from "./setup";

describe("F-40 Subcontractor results", () => {
  it("TC-F40-03 shows a subcontractor user only their own dispatches, never a sample's customer", () => {
    sentDispatch("chlorpyrifos").then((other) =>
      sentDispatch().then(({ test, dispatch }) => {
        outsourcedTest().then((draft) => {
          step("The subcontractor sees only its own sent dispatches");
          cy.signInAs("subcontractor");
          cy.visit("/my/dispatches");
          cy.contains("main table a", dispatch.code).should("be.visible");
          cy.contains("main table a", other.dispatch.code).should("not.exist");
          cy.contains("main table a", draft.dispatch.code).should("not.exist");
          cy.request(`/my/dispatches/${draft.dispatch.id}`).should((response) => {
            expect(response.redirects, "sent back to the dispatches").not.to.be.empty;
            expect(response.body).not.to.contain(draft.test.code);
          });
        });
        step("Its dispatch shows the tests, never the sample's customer");
        cy.contains("main table a", dispatch.code).click();
        cy.contains("tr", test.code).should("contain", "Cadmium (Cd)");
        cy.get("main").should("not.contain", test.sampleName).and("not.contain", test.customerName);
        cy.request(`/my/dispatches/${other.dispatch.id}`).should((response) => {
          expect(response.redirects, "sent back to the dispatches").not.to.be.empty;
          expect(response.body).not.to.contain(other.test.code);
        });
        callRefused("medilab.sample.test", "read", [[test.id], ["sample_id"]]).should("match", /not allowed to access .*\(medilab\.sample\.test\)/);
      }),
    );
  });

  it("TC-F40-04 tells the subcontractor's person in the bell that a dispatch is sent, and opens the dispatch", () => {
    sentDispatch().then(({ test, dispatch }) => {
      const title = `Dispatch sent – ${dispatch.code}`;

      step("The subcontractor's person finds the sent dispatch in the portal bell");
      cy.signInAs("subcontractor");
      cy.visit("/my");
      cy.get(".o_medilab_notification_bell .o_medilab_notification_count").should("be.visible");
      cy.get(".o_medilab_notification_bell > a").click();
      cy.contains(".o_medilab_notification_menu a", title).should("be.visible").click();

      step("The notice opens the dispatch's page");
      cy.location("pathname").should("eq", `/my/dispatches/${dispatch.id}`);
      cy.contains("tr", test.code).should("contain", "Cadmium (Cd)");

      step("The notice names the dispatch and its tests, never the sample's customer");
      cy.visit("/my/notifications");
      cy.contains("#portal-notifications a", title).click();
      cy.get("#notification-body")
        .should("contain", dispatch.code)
        .and("contain", "1 sample test")
        .and("not.contain", test.customerName)
        .and("not.contain", test.sampleName);
    });
  });
});
