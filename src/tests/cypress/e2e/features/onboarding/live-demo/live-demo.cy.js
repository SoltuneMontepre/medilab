// Accepts the demo laboratory's list, so it passes once per database; CI installs a fresh one for every run.
import { newRecord, pick } from "../../../../support/form";
import { call } from "../../../../support/odoo";
import { step } from "../../../../support/steps";

const CERTIFICATE = "VILAS 605";
// The backup list the demo data ships: the run stages it, and ends done at once when BoA cannot be reached.
const BACKUP = "../core/modules/sol_demo/static/demo/vilas_605_scope.pdf";
const LINES = 20;

// The demo keeps a run running, which would refuse starting another.
function cancelRunningRuns() {
  call("medilab.onboarding.run", "search", [[["state", "=", "running"]]]).then((runIds) => {
    if (runIds.length) {
      call("medilab.onboarding.run", "action_cancel", [runIds]);
    }
  });
}

function currentStatus(options) {
  return cy.get(".o_statusbar_status .o_arrow_button_current", options);
}

describe("Onboarding live demo", () => {
  it("TC-F176-L: an administrator turns a laboratory's list into accredited scope lines", () => {
    step("The administrator starts a run for the laboratory with its backup list");
    cy.signInAs("administrator");
    cancelRunningRuns();
    newRecord("/odoo/onboarding-runs");
    pick("organisation_id", CERTIFICATE);
    cy.get(".o_field_widget[name=scope_file] input[type=file]").selectFile(BACKUP, { force: true });
    cy.get(".o_field_widget[name=scope_file] input:not([type=file])").should("have.value", "vilas_605_scope.pdf");
    cy.get("button[name=action_start]").click();
    currentStatus({ timeout: 60000 }).should("contain", "Done");

    step("The certificate's scope lines come with suggested parameters");
    cy.contains(".o_control_panel button", "Staged Records").click();
    // The list opens grouped by what each record needs; among hundreds of lines the certificate is found by kind.
    cy.contains(".o_searchview_facet", "Needs").find(".o_facet_remove").click();
    cy.get(".o_searchview_dropdown_toggler").click();
    cy.contains(".o-dropdown--menu .o-dropdown-item", /^Kind$/).click();
    cy.get(".o_searchview_dropdown_toggler").click();
    cy.contains(".o_group_name", "Certificate").should("be.visible");
    // The row's page address is a link, so the row is opened from its kind.
    cy.contains(".o_data_row", CERTIFICATE).find("td[name=kind]").click();
    cy.get("button[name=action_open_scope_lines]").click();
    cy.get(".o_data_row td[name=suggested_by]").should(($cells) => {
      expect($cells.filter((_index, cell) => cell.textContent.trim()).length).to.be.at.least(LINES);
    });

    step("Accepting every staged record asks for the main group once");
    cy.contains(".breadcrumb-item", "Staged Records").click();
    cy.contains(".o_searchview_facet", "Kind").find(".o_facet_remove").click();
    cy.get("thead .o_list_record_selector input").click();
    // A page shows 80 records; the run staged more.
    cy.contains(".o_control_panel button", "Select all").click();
    cy.get("button[name=action_accept]").click();
    cy.get(".modal .o_field_widget[name=main_group_id] input").type("Microbiology");
    cy.contains(".o-autocomplete--dropdown-item", "Microbiology").click();
    cy.get(".modal .o_field_widget[name=field_id]").should("not.exist");
    cy.get(".modal button[name=action_confirm]").click();
    cy.get(".modal").should("not.exist");

    step("The accreditation certificate counts its scope lines");
    cy.visit("/odoo/accreditation-certificates");
    cy.contains(".o_data_row", CERTIFICATE).click();
    cy.get(".o_field_widget[name=scope_line_count]").should(($count) => {
      expect(Number($count.text())).to.be.at.least(LINES);
    });
  });
});
