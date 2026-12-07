import { openTab } from "../../../support/form";
import { callAs, refAs } from "../../../support/odoo";
import { handOver } from "../../../support/reception";
import { step } from "../../../support/steps";
import { PARAMETERS, STAFF, orderRequest, receive, scanLabel } from "./setup";

// The sample's portions in their order, with their codes and departments.
function portionsOf(sample) {
  return callAs(STAFF, "medilab.sample.portion", "search_read", [[["sample_id", "=", sample.id]]], {
    fields: ["code", "department_id"],
  });
}

// The sample's handover to the department, with what a receipt changes on it.
function handoverTo(sample, department) {
  return callAs(
    STAFF,
    "medilab.sample.handover",
    "search_read",
    [
      [
        ["sample_id", "=", sample.id],
        ["department_id", "=", department[0]],
      ],
    ],
    { fields: ["status", "received_at", "write_date"] },
  ).then(([handover]) => handover);
}

// A person of the department scans a label and the department receives the sample.
function receivedByScan(code, sample, department) {
  cy.intercept("POST", "/web/dataset/call_button/medilab.sample.scan/action_confirm").as("sampleScan");
  scanLabel(code);
  cy.wait("@sampleScan", { responseTimeout: 60000 }).its("response.body.result.params").should((params) => {
    expect(params.type).to.equal("success");
    expect(params.message).to.equal(`${department[1]} received ${sample.code}.`);
  });
  handoverTo(sample, department).its("status").should("eq", "received");
}

describe("WF-02 Sample portions", () => {
  it("TC-WF02-P1 splits a sample two departments test into portions, each department receiving its own", () => {
    orderRequest({
      lines: [
        [PARAMETERS.lead, 1],
        [PARAMETERS.coliforms, 1],
      ],
    }).then(({ samples: [sample] }) => {
      step("Sample delivery staff receive the sample, print its labels and hand it over to Chemistry and Microbiology");
      receive(sample);
      handOver(sample);
      refAs(STAFF, "sol_demo.demo_hr_department_chemistry").then(({ id: chemistryId }) =>
        portionsOf(sample).then((portions) => {
          expect(portions.map((portion) => portion.code)).to.deep.equal([`${sample.code}-1`, `${sample.code}-2`]);
          const chemistry = portions.find((portion) => portion.department_id[0] === chemistryId);
          const microbiology = portions.find((portion) => portion.department_id[0] !== chemistryId);

          step("Staff see each portion with its department on the sample's Portions tab");
          cy.signInAs("sample_delivery_staff");
          cy.openRecord(sample);
          openTab("portions");
          cy.get(".o_field_widget[name=portion_ids] .o_data_row").should("have.length", 2);
          for (const portion of portions) {
            cy.contains(".o_field_widget[name=portion_ids] .o_data_row", portion.code)
              .find("td[name=department_id]")
              .should("have.text", portion.department_id[1]);
          }

          step("Chemistry scans Microbiology's portion and is refused");
          cy.signInAs("head_of_department");
          cy.expectRefusal({
            read: () => handoverTo(sample, chemistry.department_id),
            action: () => scanLabel(microbiology.code),
            message: `${microbiology.code} is the portion of ${microbiology.department_id[1]}.`,
          });

          step("Chemistry receives the sample by scanning its own portion");
          receivedByScan(chemistry.code, sample, chemistry.department_id);

          step("Microbiology receives the sample by scanning the sample's own label");
          cy.signInAs("microbiology_tester");
          receivedByScan(sample.code, sample, microbiology.department_id);
        }),
      );
    });
  });
});
