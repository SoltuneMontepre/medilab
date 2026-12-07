import { callAs, refAs, signIn } from "../../../../support/odoo";
import { confirmSigningOnPhone, onPhone, signedInPhone } from "../../../../support/mobile";
import { PNG } from "../../../flows/wf-02-sample-reception/setup";

const STAFF = "demo.sample_delivery_staff";

// A new draft handover record of the demo reception request, listing its cabbage handed over short. Yields its id.
function draftRecord() {
  const refs = {};
  refAs(STAFF, "sol_demo.demo_test_request_reception").then(({ id }) => (refs.request = id));
  refAs(STAFF, "sol_demo.demo_sample_reception_insufficient").then(({ id }) => (refs.sample = id));
  refAs(STAFF, "sol_demo.demo_person_sample_delivery_staff").then(({ id }) => (refs.staff = id));
  refAs(STAFF, "sol_laboratory.packaging_type_bag").then(({ id }) => (refs.bag = id));
  return cy.then(() =>
    callAs(STAFF, "medilab.handover.record", "create", [
      {
        request_id: refs.request,
        handed_over_by_name: "Trần Văn Bình",
        received_by_id: refs.staff,
        sample_ids: [[0, 0, { sample_id: refs.sample, packaging_type_id: refs.bag, condition: "insufficient" }]],
      },
    ]),
  );
}

// The record as the PDF that will be issued, read on the phone, with the token its signature names.
function preview(key, recordId) {
  return onPhone(key, "GET", `/handover-records/${recordId}/preview`).then(({ status, body }) => {
    expect(status).to.eq(200);
    expect(atob(body.pdf).slice(0, 4)).to.eq("%PDF");
    return body.token;
  });
}

describe("Medilab Mobile handover record signature on the web", () => {
  it("TC-F520-A1 shows a record the customer signed on the phone as signed on that phone, with its PDF, and read-only", () => {
    draftRecord().then((recordId) => {
      signedInPhone(STAFF).then((key) => {
        onPhone(key, "GET", `/handover-records/${recordId}`).then(({ status, body: draft }) => {
          expect(status).to.eq(200);
          expect(draft.can_sign).to.eq(true);
          expect(draft.samples).to.have.length(1);
        });
        preview(key, recordId).then((token) => {
          const signature = { signature: PNG, confirmed: true, preview_token: token };
          onPhone(key, "POST", `/handover-records/${recordId}/sign`, signature).its("status").should("eq", 428);
          confirmSigningOnPhone(key);
          onPhone(key, "POST", `/handover-records/${recordId}/sign`, signature).then(({ status, body: signed }) => {
            expect(status).to.eq(200);
            expect(signed.status).to.eq("signed");
            expect(signed.can_sign).to.eq(false);
            // A signature sent again after a lost answer answers the signed record.
            onPhone(key, "POST", `/handover-records/${recordId}/sign`, signature).its("status").should("eq", 200);
            callAs(STAFF, "medilab.handover.record", "read", [
              [recordId],
              ["signature_attachment_id", "staff_signature_attachment_id"],
            ]).should(([attachments]) => {
              expect(attachments.signature_attachment_id[1]).to.eq(`${signed.code}-signature.png`);
              expect(attachments.staff_signature_attachment_id[1]).to.eq(`${signed.code}-staff-signature.png`);
            });

            signIn(STAFF);
            cy.visit(`/odoo/handover-records/${recordId}`);
            cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Signed");
            cy.get(".o_field_widget[name=signed_device_id]").should("contain", signed.signed_device);
            cy.get(".o_field_widget[name=signature_attachment_id]").should("contain", `${signed.code}-signature.png`);
            cy.get(".o_field_widget[name=staff_signature_attachment_id]").should(
              "contain",
              `${signed.code}-staff-signature.png`,
            );
            cy.get(".o_field_widget[name=attachment_id]").should("contain", `${signed.code}.pdf`);
            cy.get(".o_field_widget[name=handed_over_by_name] input").should("not.exist");
            cy.get(".o_field_widget[name=sample_ids] .o_field_x2many_list_row_add").should("not.exist");
            cy.get(".o_statusbar_buttons button[name=action_open_customer_signing]").should("not.exist");
          });
        });
      });
    });
  });

  it("TC-F518-A1 refuses a signature on the phone once the record changed after it was shown", () => {
    draftRecord().then((recordId) => {
      signedInPhone(STAFF).then((key) => {
        confirmSigningOnPhone(key);
        preview(key, recordId).then((token) => {
          callAs(STAFF, "medilab.handover.record", "read", [[recordId], ["sample_ids"]]).then(([{ sample_ids: [line] }]) =>
            callAs(STAFF, "medilab.handover.record.sample", "write", [[line], { actual_count: 2 }]),
          );
          onPhone(key, "POST", `/handover-records/${recordId}/sign`, { signature: PNG, confirmed: true, preview_token: token }).then(
            ({ status, body }) => {
              expect(status).to.eq(409);
              expect(body.error.message).to.contain("changed after it was shown");
            },
          );
          callAs(STAFF, "medilab.handover.record", "read", [[recordId], ["status"]]).its("0.status").should("eq", "draft");
        });
      });
    });
  });

});
