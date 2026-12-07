import { addLine, choose, discard, newRecord, openMenu, openTab, pick, save, search } from "../../../support/form";
import { MENU } from "../../../support/menus";
import { onPhone, signedInPhone } from "../../../support/mobile";
import { callAs, callRefused, refAs } from "../../../support/odoo";
import { BOTTLE, handOver } from "../../../support/reception";
import { step } from "../../../support/steps";
import { STAFF, draftRecord, orderCollectionTask, orderRequest, receive, staffRequest, testingTasks } from "./setup";

const ADMIN = "demo.administrator";
const ACTIONS = ".o_statusbar_buttons";
const REFUSED = new Set(["odoo.exceptions.UserError", "odoo.exceptions.ValidationError", "odoo.exceptions.AccessError"]);

// Odoo rejects the page's request of a refused action after showing its message; only that rejection is expected.
function allowRefusals() {
  cy.on("uncaught:exception", (error) => !REFUSED.has(error.exceptionName ?? error.data?.name) && error.message !== "RPC_ERROR");
}

// A working day 14 days ahead in the laboratory's time zone, as `{ iso, typed }`, `typed` in the English date format.
function workingDayAhead(days) {
  const day = new Date(Date.now() + days * 86400000);
  const local = new Date(day.toLocaleString("en-US", { timeZone: "Asia/Ho_Chi_Minh" }));
  while ([0, 6].includes(local.getDay())) local.setDate(local.getDate() + 1);
  const pad = (value) => String(value).padStart(2, "0");
  const [year, month, date] = [local.getFullYear(), pad(local.getMonth() + 1), pad(local.getDate())];
  return { iso: `${year}-${month}-${date}`, typed: `${month}/${date}/${year}` };
}

// A person scans a sample's label in Laboratory > Samples > Scan Label.
function scanLabel(code) {
  cy.visit("/odoo/action-sol_laboratory.action_medilab_sample_scan");
  cy.get(".modal .o_field_widget[name=code] input").type(code);
  cy.get(".modal button[name=action_confirm]").click();
}

// A scan that succeeded: the receipt is confirmed and the scan opens again, empty, for the next label.
function scanConfirmed() {
  cy.get(".modal .o_field_widget[name=code] input", { timeout: 180000 }).should("have.value", "");
  cy.get(".o_error_dialog").should("not.exist");
}

// The department's receipt of a sample: when and by whom.
function receipts(sample) {
  return callAs(STAFF, "medilab.sample", "read", [[sample.id], ["handover_ids"]]).then(([{ handover_ids }]) =>
    callAs(ADMIN, "medilab.sample.handover", "read", [handover_ids, ["department_id", "received_at", "received_by_id"]]),
  );
}

// The collection tasks of a sample collected again.
function collectionTasks(sample) {
  return callAs(ADMIN, "medilab.task", "search_read", [
    [
      ["document_model", "=", "medilab.sample"],
      ["document_id", "=", sample.id],
    ],
  ], { fields: ["name", "status"] });
}

describe("WF-02 manual test cases", () => {
  it("MTC-WF02-001 lets sample delivery staff create and confirm a test request with its sample, parameter, return date and report delivery", () => {
    const returnDate = workingDayAhead(14);
    step("Sample delivery staff open Test Requests and click New");
    cy.signInAs("sample_delivery_staff");
    newRecord(() => openMenu(MENU.laboratory, MENU.requests, MENU.testRequests));
    step("Staff enter the customer, the expected return date and the report's language and delivery");
    pick("customer_id", "Công ty TNHH Nước Uống Sạch");
    cy.get(".o_field_widget[name=committed_date] input").clear().type(`${returnDate.typed}{enter}`);
    choose("report_language", "Bilingual");
    choose("delivery_method", "By Email");
    step("Staff add the sample with its Lead (Pb) test");
    cy.get(".o_field_widget[name=sample_ids] .o_field_x2many_list_row_add button").click();
    cy.get(".modal .o_form_view").should("be.visible");
    cy.get(".modal .o_field_widget[name=customer_sample_name]").should("not.have.class", "o_readonly_modifier");
    cy.get(".modal .o_field_widget[name=customer_sample_name] input").type("Nước đóng chai 1");
    pick("sample_type_id", "Bottled water");
    choose("physical_state", "Liquid");
    cy.get(".modal .o_notebook .nav-link[name=tests]").click();
    addLine("test_ids");
    pick("parameter_id", "Lead (Pb)");
    cy.get(".modal .modal-footer .o_form_button_save").click();
    cy.get(".modal").should("not.exist");
    cy.get(".o_field_widget[name=sample_ids] .o_data_row").should("have.length", 1).and("contain", "Nước đóng chai 1");
    step("Staff save and confirm the test request");
    save();
    cy.get(`${ACTIONS} button[name=action_confirm]:visible`).click();
    cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Confirmed");
    cy.location("pathname").then((path) => {
      const request = { model: "medilab.test.request", id: Number(path.split("/").pop()) };
      cy.readRecord(request, ["code", "status", "committed_date", "report_language", "delivery_method", "sample_ids"]).then((read) => {
        expect(read.code, "request code").to.match(/^YC\.\d{2}\.\d{2}\.\d{4}$/);
        expect(read.status).to.equal("confirmed");
        expect(read.committed_date, "Expected Return Date").to.equal(returnDate.iso);
        expect(read.report_language).to.equal("bilingual");
        expect(read.delivery_method).to.equal("email");
        expect(read.sample_ids).to.have.length(1);
        cy.readRecord({ model: "medilab.sample", id: read.sample_ids[0] }, ["code", "status", "test_ids"]).then((sample) => {
          expect(sample.code, "lab code").to.match(/^PTN\.\d{2}\.\d{2}\.\d{4}$/);
          expect(sample.status).to.equal("expected");
          callAs(STAFF, "medilab.sample.test", "read", [sample.test_ids, ["parameter_id"]]).should((tests) =>
            expect(tests.map((test) => test.parameter_id[1])).to.deep.equal(["Lead (Pb)"]),
          );
        });
      });
    });
  });

  it("MTC-WF02-007 offers no way to create a test request without an order or to confirm one by hand with E-commerce installed", () => {
    orderRequest().then((fromOrder) => {
      refAs(ADMIN, "sol_demo.demo_customer_nuoc_sach").then((customer) => {
        for (const role of ["sample_delivery_staff", "administrator"]) {
          step(`As ${role}, the Test Requests list offers no New and creating a request without an order is refused`);
          cy.signInAs(role);
          openMenu(MENU.laboratory, MENU.requests, MENU.testRequests);
          cy.get(".o_list_renderer .o_data_row").should("have.length.greaterThan", 0);
          cy.get(".o_control_panel .o_searchview").should("be.visible");
          cy.get(".o_control_panel .o_pager_value").should("be.visible");
          cy.get(".o_control_panel .o_list_button_add").should("not.exist");
          callRefused("medilab.test.request", "create", [{ customer_id: customer.id }]).should("be.a", "string");
          step(`As ${role}, no Confirm button is shown on a test request`);
          cy.openRecord(fromOrder);
          cy.get(`${ACTIONS} button[name=action_confirm]`).should("not.exist");
          callAs(ADMIN, "medilab.test.request", "search", [[["status", "=", "draft"]]], { limit: 1 }).then((drafts) => {
            for (const id of drafts) {
              cy.openRecord({ model: "medilab.test.request", id });
              cy.get(`${ACTIONS} button[name=action_confirm]`).should("not.exist");
            }
          });
        }
      });
    });
  });

  it("MTC-WF02-012 refuses to claim again a collection task already claimed in another tab", () => {
    orderCollectionTask().then(({ task }) => {
      step("Staff open Awaiting Tasks, which lists the open collection task");
      cy.signInAs("sample_delivery_staff");
      cy.visit("/odoo/awaiting-tasks");
      search(task.order);
      cy.contains(".o_data_row", task.name).find("button[name=action_claim]").should("be.visible");
      step("The task is claimed in the first tab");
      callAs(STAFF, "medilab.task", "action_claim", [[task.id]]);
      callAs(STAFF, "medilab.task", "read", [[task.id], ["assignee_id"]]).then(([first]) => {
        expect(first.assignee_id, "first claim").to.be.an("array");
        step("Claiming it in the second tab, without reloading, is refused");
        cy.expectRefusal({
          read: () => cy.readRecord(task, ["assignee_id", "status", "write_date"]),
          action: () => cy.contains(".o_data_row", task.name).find("button[name=action_claim]").click(),
          message: `${task.name} is already claimed.`,
        });
        refAs(ADMIN, "sol_demo.demo_person_sample_delivery_staff").then((staff) =>
          cy.readRecord(task, ["assignee_id"]).its("assignee_id.0").should("eq", staff.id).and("eq", first.assignee_id[0]),
        );
      });
    });
  });

  it("MTC-WF02-016 validates a handover record's sample lines and does not offer signing a record without samples", () => {
    staffRequest().then((request) => {
      const [sample] = request.samples;
      // Another request's sample, which the selector must not offer.
      staffRequest().then((other) => {
        step("Staff create a handover record of the request without samples");
        cy.signInAs("sample_delivery_staff");
        newRecord(() => openMenu(MENU.laboratory, MENU.samples, MENU.handoverRecords));
        pick("request_id", request.code);
        cy.get(".o_field_widget[name=handed_over_by_name] input").type("Phạm Thị Hoa");
        pick("received_by_id", "Võ Văn Tài");
        save();
        cy.location("pathname").then((path) => {
          const record = { model: "medilab.handover.record", id: Number(path.split("/").pop()) };
          step("The phone does not offer Have the customer sign for the record without samples");
          signedInPhone(STAFF).then((key) =>
            onPhone(key, "GET", `/handover-records/${record.id}`).then(({ status, body }) => {
              expect(status).to.equal(200);
              expect(body.can_sign, "Have the customer sign offered").to.equal(false);
            }),
          );
          const lines = () => cy.readRecord(record, ["sample_ids", "write_date"]);

          step("A sample line with no actual sample is refused");
          addLine("sample_ids");
          pick("sample_id", sample.code);
          cy.get(".o_selected_row .o_field_widget[name=actual_count] input").clear().type("0");
          pick("packaging_type_id", "Bottle");
          choose("condition", "Good");
          cy.expectRefusal({
            read: lines,
            action: () => cy.get(".o_form_button_save").click(),
            message: "Each sample on a handover record needs at least one actual sample.",
          });
          cy.get(".o_error_dialog .btn-close").click();

          step("The same sample twice is refused");
          cy.get(".o_field_widget[name=sample_ids] .o_data_row td[name=actual_count]").first().click();
          cy.get(".o_selected_row .o_field_widget[name=actual_count] input").clear();
          cy.get(".o_selected_row .o_field_widget[name=actual_count] input").type("1");
          save();
          cy.readRecord(record, ["sample_ids"]).its("sample_ids").should("have.length", 1);
          addLine("sample_ids");
          pick("sample_id", sample.code);
          pick("packaging_type_id", "Bottle");
          choose("condition", "Good");
          cy.get(".o_field_widget[name=sample_ids] .o_data_row").should("have.length", 2);
          cy.expectRefusal({
            read: lines,
            action: () => cy.get(".o_form_button_save").click(),
            message: "This sample is already on the handover record.",
          });
          cy.get(".o_error_dialog .btn-close").click();

          step("The Sample selector of a new line lists only the request's samples");
          addLine("sample_ids");
          cy.get(".o_selected_row .o_field_widget[name=sample_id] input").clear().type("PTN");
          cy.get(".o-autocomplete--dropdown-item").should("have.length.greaterThan", 0);
          cy.get(".o-autocomplete--dropdown-item:not(.o_m2o_dropdown_option)").should(($items) => {
            const offered = [...$items].map((item) => item.textContent.trim()).filter(Boolean);
            expect(offered, "samples offered").not.to.be.empty;
            for (const code of offered) expect(request.samples.map((item) => item.code), "sample of the request").to.include(code);
            expect(offered, "another request's sample").not.to.include(other.samples[0].code);
          });
          cy.get(".o_selected_row .o_field_widget[name=sample_id] input").type("{esc}");
          discard();
        });
      });
    });
  });

  it("MTC-WF02-026 refuses an unknown lab code, keeps the first receipt on a second scan and refuses a person in no department", () => {
    const unknown = "PTN.99.12.9999";
    staffRequest().then(({ samples: [sample] }) => {
      receive(sample);
      handOver(sample);
      cy.signInAs("head_of_department");
      scanLabel(sample.code);
      scanConfirmed();
      receipts(sample).then((first) => {
        expect(first, "handovers").to.have.length(1);
        expect(first[0].received_at, "received").to.be.a("string");
        step("Scanning an unknown lab code is refused");
        allowRefusals();
        scanLabel(unknown);
        cy.contains(".o_error_dialog", `No sample has the lab code ${unknown}.`, { timeout: 180000 }).should("be.visible");
        receipts(sample).should("deep.equal", first);

        step("A second scan confirms the receipt again and keeps the first Received At and Received By");
        cy.get(".o_error_dialog .btn-close").click();
        scanLabel(sample.code);
        scanConfirmed();
        receipts(sample).should("deep.equal", first);
        cy.openRecord(sample);
        openTab("handovers");
        cy.get(".o_field_widget[name=handover_ids] .o_data_row")
          .should("have.length", 1)
          .and("contain", "Chemistry")
          .and("contain", first[0].received_by_id[1]);

        step("The lab head, in no department, is refused");
        cy.signInAs("lab_head");
        allowRefusals();
        scanLabel(sample.code);
        cy.contains(".o_error_dialog", "You are not in a department that receives samples.", { timeout: 180000 }).should("be.visible");
        receipts(sample).should("deep.equal", first);
      });
    });
  });

  it("MTC-WF02-029 refuses to receive a sample of a draft test request", () => {
    staffRequest({ confirm: false }).then((request) => {
      const [sample] = request.samples;
      const message = `The samples of test request ${request.code} are received once it is confirmed.`;
      callAs(STAFF, "medilab.test.request", "read", [[request.id], ["status"]]).its("0.status").should("eq", "draft");
      step("Staff open the sample of the draft request: it says why it waits and offers no receipt");
      cy.signInAs("sample_delivery_staff");
      cy.openRecord(sample);
      cy.contains(".o_form_sheet .alert-warning", message).should("be.visible");
      for (const action of ["action_receive_entered", "action_open_receive_more"]) {
        cy.get(`${ACTIONS} button[name=${action}]`).should("not.exist");
      }
      step("Receiving it anyway is refused; the sample stays expected and no testing task is queued");
      refAs(STAFF, BOTTLE).then(({ id }) => callRefused("medilab.sample", "action_receive", [[sample.id], 1, id, "good"]).should("eq", message));
      cy.readRecord(sample, ["status", "received_at"]).should("deep.include", { status: "expected", received_at: false });
      testingTasks(sample).should("be.empty");

      step("Its handover record says the customer signs once the request is confirmed and offers no signing");
      draftRecord(request, sample).then((id) => {
        const record = { model: "medilab.handover.record", id };
        cy.openRecord(record);
        cy.readRecord(record, ["code"]).then(({ code }) => {
          const notice = `Handover record ${code} is signed once test request ${request.code} is confirmed.`;
          cy.contains(".o_form_sheet .alert-warning", notice).should("be.visible");
        });
        cy.get(`${ACTIONS} button[name=action_open_customer_signing]`).should("not.exist");
      });
    });
  });

  it("MTC-WF02-033 lets only the head of a testing department ask once for more, and receiving more needs the number of samples", () => {
    staffRequest().then(({ samples: [sample] }) => {
      receive(sample, "insufficient", "Chỉ có 50 ml.");
      callAs(STAFF, "medilab.sample", "read", [[sample.id], ["status"]]).its("0.status").should("eq", "on_hold");
      step("A Chemistry tester who is not the head is refused");
      cy.signInAs("tester");
      cy.openRecord(sample);
      callRefused("medilab.sample", "action_request_recollection", [[sample.id]]).should(
        "eq",
        `Only the head of a department that tests ${sample.code} asks for it to be collected again.`,
      );
      collectionTasks(sample).should("be.empty");

      step("The head of Chemistry asks to collect it again, after which Collect Again is hidden");
      cy.signInAs("head_of_department");
      cy.openRecord(sample);
      cy.get(`${ACTIONS} button[name=action_request_recollection]:visible`).click();
      cy.get(".modal .modal-footer .btn-primary").click();
      cy.get(".o_field_widget[name=recollection_requested_at]").invoke("text").should("match", /\d/);
      cy.reload();
      cy.get(".o_form_view").should("be.visible");
      cy.get(`${ACTIONS} button[name=action_request_recollection]`).should("not.exist");
      collectionTasks(sample).should("have.length", 1);

      step("Receiving more without the number of samples is refused");
      cy.signInAs("sample_delivery_staff");
      cy.openRecord(sample);
      cy.get(`${ACTIONS} button[name=action_open_receive_more]:visible`).click();
      cy.get(".modal .o_field_widget[name=received_count] input").clear().type("0");
      cy.get(".modal .o_field_widget[name=sufficient] input").check();
      cy.expectRefusal({
        read: () => cy.readRecord(sample, ["status", "recollection_requested_at"]),
        action: () => cy.get(".modal button[name=action_confirm]").click(),
        message: "Enter the number of physical samples received.",
      });
    });
  });
});
