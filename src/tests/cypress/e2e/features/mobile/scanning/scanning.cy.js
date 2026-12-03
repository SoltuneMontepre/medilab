import { callAs, refAs, signIn } from "../../../../support/odoo";
import { onPhone, signedInPhone } from "../../../../support/mobile";
import { receive, signedRecord, staffRequest } from "../../../flows/wf-02-sample-reception/setup";

const TESTER = "demo.tester";
const HEAD = "demo.head_of_department";
const RECEPTION = "demo.sample_delivery_staff";

describe("Medilab Mobile scanning on the web", () => {
  it("TC-F517-A1 shows the receipt scanned on the phone on the web, and offers only the tester's department tasks", () => {
    refAs(HEAD, "sol_demo.demo_sample_label_scan").then(({ id: sampleId }) => {
      refAs(HEAD, "sol_demo.demo_task_sample_test_label_scan_lead").then(({ id: leadTaskId }) => {
        signedInPhone(TESTER).then((key) => {
          onPhone(key, "GET", `/samples/${sampleId}`).then(({ status, body: sample }) => {
            expect(status).to.eq(200);
            expect(sample.customer).to.eq(null);
            expect(sample.tasks.map(({ id }) => id)).to.deep.eq([leadTaskId]);

            signedInPhone(RECEPTION).then((receptionKey) => {
              onPhone(receptionKey, "POST", "/samples/receive", { code: sample.code }).then(({ status: refused, body }) => {
                expect(refused).to.eq(409);
                expect(body.error.code).to.eq("action_refused");
                expect(body.error.message).to.contain(sample.code);
              });
            });

            onPhone(key, "POST", "/samples/receive", { code: sample.code }).then(({ status: receivedStatus, body: received }) => {
              expect(receivedStatus).to.eq(200);
              expect(received.handover.received_at).to.be.a("string");
              const receivedBy = received.handover.received_by;

              signIn(HEAD);
              cy.visit(`/odoo/medilab.sample/${sampleId}`);
              cy.get(".o_notebook .nav-link[name=handovers]").click();
              cy.contains('.o_field_widget[name="handover_ids"] .o_data_row', received.handover.department)
                .should("contain", receivedBy);
            });
          });
        });
      });
    });
  });

  it("TC-F519-A1 hands two labelled, received samples scanned on the phone over to a department, each delivering on the web", () => {
    staffRequest({ samples: [["sol_demo.demo_test_parameter_lead"], ["sol_demo.demo_test_parameter_lead"]] }).then((request) => {
      const [first, second] = request.samples;
      for (const sample of request.samples) {
        receive(sample);
        signedRecord(request, sample);
      }
      signedInPhone(RECEPTION).then((key) => {
        onPhone(key, "GET", `/samples/lookup?code=${first.code}`).then(({ body: unlabelled }) => {
          expect(unlabelled.label_printed).to.eq(false);
          expect(unlabelled.handover_departments).to.deep.eq([]);
        });
        refAs(RECEPTION, "sol_demo.demo_hr_department_chemistry").then(({ id: chemistry }) => {
          onPhone(key, "POST", "/sample-handovers", { sample_ids: [first.id], department_id: chemistry }).then(({ status, body }) => {
            expect(status).to.eq(409);
            expect(body.error.message).to.contain("Print the label");
          });
          callAs(RECEPTION, "medilab.test.request", "action_print_labels", [[request.id]]);
          onPhone(key, "GET", `/samples/lookup?code=${second.code}`).then(({ body: labelled }) => {
            expect(labelled.handover_departments.map(({ id }) => id)).to.deep.eq([chemistry]);
          });
          onPhone(key, "POST", "/sample-handovers", { sample_ids: [first.id, second.id], department_id: chemistry }).then(({ status, body }) => {
            expect(status).to.eq(200);
            expect(body.samples).to.have.length(2);
          });

          signIn(RECEPTION);
          cy.visit("/odoo/sample-handovers");
          for (const sample of request.samples) {
            cy.contains(".o_data_row", sample.code).should("contain", "Delivering").and("contain", "Chemistry");
          }
        });
      });
    });
  });
});
