// Accepts the demo certificate, so it passes once per database; CI installs a fresh one for every run.
import { newRecord } from "../../../../support/form";
import { call } from "../../../../support/odoo";

// The demo's offline organisation and the certificate of another laboratory's page its runs staged for review.
const ORGANISATION_CODE = "VILAS 677";
// An organisation shows under its accreditation number.
const ORGANISATION = `${ORGANISATION_CODE} - Công ty Cổ phần Dịch vụ Khoa học Công nghệ Chấn Nam`;
const CERTIFICATE = "VILAS 1257";
const CERTIFICATE_PAGE = "https://www.boa.gov.vn/vi/cong-ty-tnhh-moi-truong-khoa-hoc-cong-nghe-giang-son";

// The demo keeps a run running, which would refuse starting another.
function cancelRunningRuns() {
  call("medilab.onboarding.run", "search", [[["state", "=", "running"]]]).then((runIds) => {
    if (runIds.length) {
      call("medilab.onboarding.run", "action_cancel", [runIds]);
    }
  });
}

function currentStatus() {
  return cy.get(".o_statusbar_status .o_arrow_button_current");
}

describe("Onboarding", () => {
  it("TC-F176: an administrator runs a collection, accepts a certificate's methods into the catalog and opens its origin", () => {
    cy.signInAs("administrator");
    cancelRunningRuns();

    newRecord("/odoo/onboarding-runs");
    // A database that refreshed BoA lists the same laboratory under the live source too, after the demo's own.
    cy.get(".o_field_widget[name=organisation_id] input").type(ORGANISATION_CODE);
    cy.contains(".o-autocomplete--dropdown-item", ORGANISATION).click();
    cy.get("button[name=action_start]").click();
    // The demo organisation's source is turned off, so the run has nothing to fetch.
    currentStatus().should("contain", "Done");

    cy.visit("/odoo/staged-records");
    cy.contains(".o_group_name", "Ready to Accept").should("be.visible");
    cy.contains(".o_data_row", CERTIFICATE).click();
    cy.get("button[name=action_accept]").click();
    cy.get(".modal .o_field_widget[name=field_id] input").type("Chemical");
    cy.contains(".o-autocomplete--dropdown-item", "Chemical").click();
    cy.get(".modal button[name=action_confirm]").click();
    currentStatus().should("contain", "Accepted");

    // The methods go into the catalog; the administrator adds the certificate's scope lines by hand.
    const codes = ["TCVN 6492:2011 (ISO 10523:2008)", "TCVN 6658:2000", "TCVN 8126:2009"];
    call("medilab.testing.method", "search_read", [[["code", "in", codes]]], { fields: ["code"] }).then((methods) => {
      expect(methods.map(({ code }) => code).sort()).to.deep.equal(codes);
    });
    cy.visit("/odoo/accreditation-certificates");
    cy.contains(".o_data_row", CERTIFICATE).click();
    cy.get(".o_field_widget[name=scope_line_ids] .o_data_row").should("not.exist");
    cy.get("button[name=action_open_onboarding_origin]").click();
    cy.contains(".o_data_row", CERTIFICATE_PAGE).click();

    cy.get(".o_field_widget[name=external_key]").should("have.text", CERTIFICATE);
  });

  it("TC-F176: a finished run without a scope file shows the scope file empty", () => {
    cy.signInAs("administrator");
    call("medilab.onboarding.run", "search", [[["state", "=", "done"]]], { limit: 1 }).then(([runId]) => {
      cy.visit(`/odoo/onboarding-runs/${runId}`);
    });
    currentStatus().should("contain", "Done");

    cy.get(".o_field_widget[name=scope_file]").should("have.text", "");
  });
});
