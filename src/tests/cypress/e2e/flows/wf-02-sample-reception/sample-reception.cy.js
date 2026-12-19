import { choose, newRecord, openMenu, openRow, openTab, pick, save, search } from "../../../support/form";
import { MENU } from "../../../support/menus";
import { confirmSigningOnPhone, onPhone, signedInPhone } from "../../../support/mobile";
import { call, callAs, callRefused, refAs } from "../../../support/odoo";
import { BOTTLE, handOver, signShown } from "../../../support/reception";
import { step } from "../../../support/steps";
import { orderAt } from "../wf-01-order-to-test-request/setup";
import { sentDispatch } from "../wf-05-outsourced-testing/setup";
import { PARAMETERS, PNG, STAFF, draftRecord, freeAppointment, orderCollectionTask, orderRequest, receive, reminderLeadTo, restoreReminderLead, scanLabel, signedRecord, staffRequest, testingTasks } from "./setup";

const HEAD = "demo.head_of_chemistry";
const SALES = "demo.sales";

// Sample delivery staff record a sample's receipt on its open form: one physical sample, in a bottle.
function fillReceipt(condition, note) {
  cy.get(".o_field_widget[name=received_count] input").clear().type("1");
  pick("packaging_type_id", "Bottle");
  choose("condition", condition);
  if (note) {
    cy.get(".o_field_widget[name=condition_note] textarea").type(note);
  }
  cy.get(".o_field_widget[name=storage_location] input").type("Tủ lạnh 2");
}

// Moves the open week calendar on to the week of `stored`, a time as Odoo stores it, in the zone the calendar shows: an
// appointment just after midnight or late in the week falls in a later week than the one the calendar opens on.
function showWeekOf(stored) {
  cy.window().then((win) => {
    const day = win.luxon.DateTime.fromMillis(Date.parse(`${stored.replace(" ", "T")}Z`)).toISODate();
    cy.get(".fc-col-header-cell[data-date]")
      .first()
      .invoke("attr", "data-date")
      .then((weekStart) => {
        const weeks = Math.floor((Date.parse(`${day}T00:00:00Z`) - Date.parse(`${weekStart}T00:00:00Z`)) / (7 * 86400000));
        Cypress._.times(weeks, () => cy.get(".o_calendar_button_next").click());
      });
    cy.get(`.fc-col-header-cell[data-date="${day}"]`).should("exist");
  });
}

// Sample delivery staff record a sample's receipt on its form.
function receiveOnForm(sample, condition, note) {
  cy.openRecord(sample);
  fillReceipt(condition, note);
}

// Sample delivery staff fill in a handover record of one sample on the web, adjusting the expected samples to the
// `actual` ones handed over and choosing their `packaging` from the list. Choosing the request lists its samples still
// to be handed over, so staff fill in the sample's line, or add one for a sample already handed over (`listed` false).
// `list` opens the list of handover records.
function fillHandoverRecord(request, sample, { actual, packaging = "Bottle", listed = true, list = "/odoo/handover-records" } = {}) {
  newRecord(list);
  pick("request_id", request.code);
  cy.get(".o_field_widget[name=handed_over_by_name] input").clear().type("Phạm Thị Hoa");
  pick("received_by_id", "Võ Văn Tài");
  if (listed) {
    cy.contains(".o_field_widget[name=sample_ids] .o_data_row", sample.code).find("td[name=packaging_type_id]").click();
  } else {
    cy.get(".o_field_widget[name=sample_ids] .o_field_x2many_list_row_add button").click();
    pick("sample_id", sample.code);
  }
  if (actual) {
    cy.get(".o_selected_row .o_field_widget[name=actual_count] input").clear().type(String(actual));
  }
  pick("packaging_type_id", packaging);
  choose("physical_state", "Liquid");
  choose("condition", "Good");
  save();
  return cy.location("pathname").then((path) => ({ model: "medilab.handover.record", id: Number(path.split("/").pop()) }));
}

// Sample delivery staff claim the collection task a request to collect the sample again queued for them, collect it and
// receive the sample brought back.
function collectAgain(sample) {
  const name = `Collect ${sample.code} again`;
  cy.signInAs("sample_delivery_staff");
  cy.visit("/odoo/awaiting-tasks");
  search(name);
  cy.contains(".o_data_row", name).find("button[name=action_claim]").click();
  cy.contains(".o_data_row", name).should("not.exist");
  cy.visit("/odoo/my-tasks");
  search(name);
  cy.contains("td[name=document_ref_code] button", sample.code).click();
  cy.get(".o_statusbar_buttons button[name=action_open_receive_more]").click();
  cy.contains(".modal", sample.code).should("be.visible");
  cy.readRecord(sample, ["status", "received_count"]).should("include", { status: "on_hold", received_count: 1 });
  cy.get(".modal .o_field_widget[name=received_count] input").clear().type("2");
  cy.get(".modal .o_field_widget[name=sufficient] input").check();
  cy.get(".modal button[name=action_confirm]").click();
  cy.get(".o_statusbar_buttons button[name=action_open_receive_more]").should("not.exist");
  cy.readRecord(sample, ["condition", "received_count"]).should("include", { condition: "good", received_count: 2 });
}

// A department's receipt of a sample, once its label has been scanned; the scan opens again for the next label.
function scanned(code, open) {
  cy.intercept("POST", "/web/dataset/call_button/medilab.sample.scan/action_confirm").as("sampleScan");
  scanLabel(code, open);
  cy.wait("@sampleScan", { responseTimeout: 60000 }).its("response.body.result").should((action) => {
    expect(action.tag).to.equal("display_notification");
    expect(action.params.type).to.equal("success");
    expect(action.params.message).to.include(code);
  });
  cy.get(".modal .o_field_widget[name=code] input").should("have.value", "");
}

describe("WF-02 Sample reception and handover", () => {
  // A failed reminder test leaves the reminder lead as it found it.
  afterEach(() => restoreReminderLead());

  it("TC-WF02-M receives, labels and hands over a sample the customer brings", () => {
    orderRequest().then((request) => {
      const [sample] = request.samples;
      step("Sample delivery staff open the sample the customer brings");
      cy.signInAs("sample_delivery_staff");
      // Test requests stay decoupled from payment and wait in Confirmed until samples arrive.
      cy.readRecord(request, ["status"]).its("status").should("eq", "confirmed");
      openMenu(MENU.laboratory, MENU.samples, MENU.sampleList);
      openRow(sample.code);
      cy.get(".o_field_widget[name=sample_type_id]").find("input").should("not.exist");
      callRefused("medilab.sample", "write", [[sample.id], { note: "Change the sample's general notes" }]).should("contain", "Edit");
      step("Staff check the expected containers and record the samples received and their packaging, typing no amount");
      // Staff see the containers expected from the accepted quotation before they record the actual handover.
      openTab("expected_sampling");
      cy.get(".o_field_widget[name=expected_sample_count]").should("contain", "1");
      cy.get(".o_field_widget[name=expected_sampling_ids] .o_data_row").should("have.length", 1).and("contain", "Polyethylene bottle");
      choose("physical_state", "Liquid");
      cy.get(".o_field_widget[name=received_quantity]").should("not.exist");
      fillReceipt("Good");
      cy.get(".o_statusbar_buttons button[name=action_receive_entered]").click();
      cy.get(".o_statusbar_buttons button[name=action_receive_entered]").should("not.exist");
      cy.readRecord(sample, ["status", "physical_state", "received_count", "packaging_type_id", "storage_location"]).should((read) => {
        expect(read).to.include({ status: "received", physical_state: "liquid", received_count: 1, storage_location: "Tủ lạnh 2" });
        expect(read.packaging_type_id[1], "packaging").to.equal("Bottle");
      });
      cy.readRecord(request, ["status"]).its("status").should("eq", "sample_received");

      step("Staff fill in the handover record, which the customer signs");
      fillHandoverRecord(request, sample, { listed: false, list: () => openMenu(MENU.laboratory, MENU.samples, MENU.handoverRecords) }).then((record) => {
        // The line shows the containers and amounts expected beside the packaging chosen.
        cy.get(".o_field_widget[name=sample_ids] .o_data_row td[name=expected_sampling]").should("contain", "Polyethylene bottle");
        cy.get(".o_field_widget[name=sample_ids] .o_data_row td[name=packaging_type_id]").should("contain", "Bottle");
        callRefused("medilab.test.request", "action_print_labels", [[request.id]]).should("contain", "sign the handover record");
        // The customer signs on the phone of sample delivery staff.
        signShown(record.id, PNG);
        cy.reload();
        cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Signed");
      });

      step("Staff print the labels of the samples the customer signed for");
      // The received sample waits in the central store, handed over to nobody.
      cy.readRecord(sample, ["handover_ids"]).its("handover_ids").should("have.length", 0);
      openMenu(MENU.laboratory, MENU.requests, MENU.testRequests);
      openRow(request.code);
      cy.intercept("POST", "/report/download").as("labels");
      cy.get(".o_statusbar_buttons button[name=action_print_labels]").click();
      cy.wait("@labels").its("response.headers.content-type").should("include", "application/pdf");
      cy.readRecord(sample, ["label_printed_at"]).its("label_printed_at").should("be.a", "string");
      testingTasks(sample).should("have.length", 0);

      step("Staff hand the labelled sample over to the department that tests it");
      openMenu(MENU.laboratory, MENU.samples, MENU.sampleList);
      search(sample.code);
      cy.contains(".o_data_row", sample.code).find(".o_list_record_selector input").check();
      cy.contains(".o_control_panel button, .o_list_buttons button", "Hand Over").click();
      // Chemistry alone tests the sample, so the wizard hands it over there.
      cy.get(".modal .o_field_widget[name=department_ids] .o_tag").should("have.length", 1).and("contain", "Chemistry");
      cy.get(".modal button[name=action_confirm]").click();
      cy.get(".modal").should("not.exist");
      cy.readRecord(sample, ["handover_ids", "status"]).then(({ handover_ids, status }) => {
        expect(status).to.equal("received");
        cy.readRecord({ model: "medilab.sample.handover", id: handover_ids[0] }, ["status"]).its("status").should("eq", "delivering");
      });

      step("The head of department scans the label, which queues the sample's testing task");
      cy.signInAs("head_of_chemistry");
      scanned(sample.code);
      cy.readRecord(sample, ["handover_ids", "status"]).then(({ handover_ids, status }) => {
        expect(status).to.equal("in_department");
        cy.readRecord({ model: "medilab.sample.handover", id: handover_ids[0] }, ["received_at", "status"]).should((handover) => {
          expect(handover.received_at).to.be.a("string");
          expect(handover.status).to.equal("received");
        });
      });
      testingTasks(sample).should((tasks) => {
        expect(tasks, "testing tasks").to.have.length(1);
        expect(tasks[0].department_id[1]).to.equal("Chemistry");
        expect(tasks[0].status).to.equal("open");
      });
    });
  });

  it("TC-WF02-A1 collects the samples at the customer's site: starts the trip, records them, has the record signed and confirms their arrival", () => {
    // Sales starts the collection on the confirmed order; the task waits in the queue of sample delivery staff.
    orderCollectionTask().then(({ request, task }) => {
      const [sample] = request.samples;
      step("Sample delivery staff claim the collection task from the queue");
      cy.signInAs("sample_delivery_staff");
      cy.visit("/odoo/awaiting-tasks");
      search(task.order);
      cy.contains(".o_data_row", task.name).find("button[name=action_claim]").click();
      cy.readRecord(task, ["status", "planned_start"]).should((read) => {
        expect(read.status).to.equal("assigned");
        expect(read.planned_start).to.equal(false);
      });
      step("Staff open the related test request from My Tasks to reach the collection's actions");
      cy.visit("/odoo/my-tasks");
      search(task.name);
      cy.contains("td[name=document_ref_code] button", request.code).click();
      cy.get(".o_field_widget[name=code]").should("contain.text", request.code);
      cy.contains(".o_statusbar_buttons button", "Samples Arrived").should("not.exist");
      step("Staff start the collection when they leave for the customer's site");
      cy.contains(".o_statusbar_buttons button", "Start Collection").click();
      for (const each of request.samples) {
        cy.contains(".modal .o_data_row", each.code).should("contain.text", "Expected");
        cy.readRecord(each, ["status"]).its("status").should("eq", "expected");
      }
      cy.get(".modal button[name=action_confirm]").click();
      cy.contains(".o_statusbar_buttons button", "Samples Arrived").should("be.visible");
      cy.contains(".o_statusbar_buttons button", "Handover Record").should("be.visible");
      for (const each of request.samples) {
        cy.readRecord(each, ["status"]).its("status").should("eq", "collecting");
      }
      // What is recorded at the site, the photo and the signature come from the phone of sample delivery staff.
      signedInPhone(STAFF).then((key) => {
        onPhone(key, "GET", `/tasks/${task.id}`).then(({ body: started }) => {
          const recordId = started.handover_record_id;
          expect(recordId, "draft handover record").to.be.a("number");
          step("Staff record each sample's state, number of samples, packaging from the list and condition at the site, and photograph it");
          refAs(STAFF, BOTTLE).then(({ id: bottle }) => {
            onPhone(key, "GET", "/packaging-types").its("body.packaging_types").should("deep.include", { id: bottle, name: "Bottle" });
            for (const each of request.samples) {
              onPhone(key, "PUT", `/handover-records/${recordId}/samples/${each.id}`, {
                physical_state: "liquid",
                actual_count: 2,
                packaging_type_id: bottle,
                condition: "good",
              })
                .its("status")
                .should("eq", 200);
            }
          });
          callAs(STAFF, "medilab.sample", "action_attach_photo", [[sample.id], PNG, "collection.png"]);

          step("Confirming the arrival before the customer signs is refused");
          cy.expectRefusal({
            read: () => cy.readRecord(sample, ["status", "write_date"]),
            action: () => {
              cy.contains(".o_statusbar_buttons button", "Samples Arrived").click();
              cy.get(".modal button[name=action_confirm]").click();
            },
            message: "Have the customer sign the handover record",
          });
          cy.get(".o_error_dialog .modal-footer .btn-primary").click();
          cy.contains(".modal .modal-footer button", "Discard").click();

          step("The customer reads the handover record and signs it on the phone");
          confirmSigningOnPhone(key);
          onPhone(key, "GET", `/handover-records/${recordId}/preview`).then(({ body: preview }) =>
            onPhone(key, "POST", `/handover-records/${recordId}/sign`, {
              signature: PNG,
              confirmed: true,
              preview_token: preview.token,
            })
              .its("body.status")
              .should("eq", "signed"),
          );

          step("Back at the laboratory, staff confirm the samples arrived and name where they are stored");
          cy.reload();
          cy.contains(".o_statusbar_buttons button", "Samples Arrived").click();
          cy.contains(".modal .o_field_widget[name=receiving_line_ids] .o_data_row", sample.code).within(() => {
            cy.get("td[name=actual_count]").should("have.text", "2");
            cy.get("td[name=packaging_type_id]").should("contain.text", "Bottle");
          });
          cy.readRecord(sample, ["status", "received_count"]).should("include", { status: "collecting", received_count: 0 });
          cy.get(".modal .o_field_widget[name=storage_location] input").type("Tủ lạnh 2");
          cy.get(".modal button[name=action_confirm]").click();
          cy.get(".modal").should("not.exist");
          cy.readRecord(sample, ["status", "physical_state", "received_count", "packaging_type_id", "storage_location", "photo_ids"]).should(
            (read) => {
              expect(read).to.include({
                status: "received",
                physical_state: "liquid",
                received_count: 2,
                storage_location: "Tủ lạnh 2",
              });
              expect(read.packaging_type_id[1], "packaging").to.equal("Bottle");
              expect(read.photo_ids).to.have.length(1);
            },
          );
          // The arrival ends the trip, whose task still opens the record the customer signed.
          cy.readRecord(task, ["status"]).its("status").should("eq", "done");
          cy.contains(".o_statusbar_buttons button", "Samples Arrived").should("not.exist");
          onPhone(key, "GET", `/tasks/${task.id}`).its("body").should((done) => {
            expect(done.actions.done, "Mark done").to.equal(false);
            expect(done.handover_record_id).to.equal(recordId);
            expect(done.handover_record_signed).to.equal(true);
          });
        });
      });
    });
  });

  it("keeps Tasks search clear of the Timeline switch at tablet and desktop widths", () => {
    cy.signInAs("sample_delivery_staff");
    cy.visit("/odoo/my-tasks");
    for (const view of ["list", "timeline"]) {
      const viewButton = `.o_cp_switch_buttons_left button.o_${view}`;
      cy.get(viewButton).click();
      cy.get(viewButton).should("have.attr", "aria-pressed", "true");
      for (const width of [1024, 1440]) {
        cy.viewport(width, 900);
        cy.get(".o_control_panel").should(($panel) => {
          const timeline = $panel.find(".o_cp_switch_buttons_left button.o_timeline")[0];
          const searchBar = $panel.find(".o_cp_searchview")[0];
          expect(timeline, "Timeline switch").to.exist;
          expect(searchBar, "Search bar").to.exist;
          const switchBounds = timeline.getBoundingClientRect();
          const searchBounds = searchBar.getBoundingClientRect();
          expect(switchBounds.width, "Timeline switch width").to.be.greaterThan(0);
          expect(searchBounds.width, "Search bar width").to.be.greaterThan(0);
          const overlaps =
            switchBounds.left < searchBounds.right && switchBounds.right > searchBounds.left &&
            switchBounds.top < searchBounds.bottom && switchBounds.bottom > searchBounds.top;
          expect(overlaps, `${view} overlap at ${width}px`).to.equal(false);
        });
      }
    }
  });

  it("Sales sees sample statuses before scheduling collection and cancelling the test request", () => {
    orderAt("paid").then((order) => {
      cy.viewport(960, 720);
      cy.signInAs("sales");
      cy.openRecord(order);
      cy.get(".o_statusbar_buttons button[name=action_start_sample_collection]").click();
      cy.contains(".modal th", "Trạng Thái").should("be.visible");
      cy.contains(".modal td", "Đang chờ mẫu").should("be.visible");
      cy.get(".modal .modal-footer .btn-secondary").click();

      cy.readRecord(order, ["test_request_id"]).then(({ test_request_id: [id] }) => {
        const request = { model: "medilab.test.request", id };
        cy.openRecord(request);
        cy.get(".o_statusbar_buttons button[name=action_open_request_cancellation]").click();
        cy.contains(".modal .o_data_row", "Đang chờ mẫu").should("be.visible");
        cy.readRecord(request, ["status"]).its("status").should("eq", "confirmed");
        cy.get(".modal button[name=action_confirm]").click();
        cy.get(".o_form_view .o_arrow_button_current").should("contain.text", "Đã hủy");
        cy.readRecord(request, ["status"]).its("status").should("eq", "cancelled");
      });
    });
  });

  it("TC-WF02-E9 ends a collection on which the customer hands nothing over as failed, and the salesperson starts another", () => {
    orderCollectionTask().then(({ request, task }) => {
      step("Sample delivery staff claim and start the collection");
      callAs(STAFF, "medilab.task", "action_claim", [[task.id]]);
      callAs(STAFF, "medilab.task", "action_start", [[task.id]]);
      cy.signInAs("sample_delivery_staff");
      cy.visit("/odoo/my-tasks");
      search(task.name);
      cy.contains("td[name=document_ref_code] button", request.code).click();
      cy.get(".o_field_widget[name=code]").should("contain.text", request.code);
      cy.contains(".o_statusbar_buttons button", "Mark Done").should("not.exist");

      step("Nobody is at the site: staff record the failed collection with its reason");
      cy.contains(".o_statusbar_buttons button", "Collection Failed").click();
      cy.get(".modal .o_field_widget[name=reason] textarea").type("Không có ai ở nơi lấy mẫu");
      cy.get(".modal button[name=action_confirm]").click();
      cy.get(".modal").should("not.exist");
      cy.contains(".o_statusbar_buttons button", "Collection Failed").should("not.exist");
      cy.readRecord(task, ["status", "cancel_reason"]).should("include", {
        status: "cancelled",
        cancel_reason: "Không có ai ở nơi lấy mẫu",
      });
      for (const each of request.samples) {
        cy.readRecord(each, ["status"]).its("status").should("eq", "expected");
      }

      step("The order shows the failed collection, its salesperson is told and starts another collection");
      callAs(SALES, "sale.order", "search_read", [[["name", "=", task.order]]], { fields: ["collection_stage", "collection_failure_reason"] }).then(
        ([order]) => {
          expect(order).to.include({ collection_stage: "failed", collection_failure_reason: "Không có ai ở nơi lấy mẫu" });
          callAs(SALES, "mail.message", "search_count", [
            [
              ["model", "=", "sale.order"],
              ["res_id", "=", order.id],
              ["subtype_id.code", "=", "collection.failed"],
            ],
          ]).should("eq", 1);
          cy.signInAs("sales");
          cy.openRecord({ model: "sale.order", id: order.id });
          openTab("sample_collection");
          cy.get(".o_field_widget[name=collection_failure_reason]").should("contain.text", "Không có ai ở nơi lấy mẫu");
          callAs(SALES, "sale.order", "action_start_sample_collection", [[order.id]]);
          cy.readRecord({ model: "sale.order", id: order.id }, ["collection_stage"]).its("collection_stage").should("eq", "waiting");
        },
      );
    });
  });

  it("TC-WF02-E10 corrects on the phone a signed handover record of a trip not yet arrived, and the arrival receives what the correction holds", () => {
    orderCollectionTask().then(({ request, task }) => {
      callAs(STAFF, "medilab.task", "action_claim", [[task.id]]);
      callAs(STAFF, "medilab.task", "action_start", [[task.id]]);
      signedInPhone(STAFF).then((key) => {
        // Records every sample of the trip at the site in the physical state and number of bottles given, and has the
        // customer sign.
        const recordAndSign = (recordId, state, count) => {
          refAs(STAFF, BOTTLE).then(({ id: bottle }) => {
            for (const each of request.samples) {
              onPhone(key, "PUT", `/handover-records/${recordId}/samples/${each.id}`, {
                physical_state: state,
                actual_count: count,
                packaging_type_id: bottle,
                condition: "good",
              })
                .its("status")
                .should("eq", 200);
            }
          });
          onPhone(key, "GET", `/handover-records/${recordId}/preview`).then(({ body: preview }) =>
            onPhone(key, "POST", `/handover-records/${recordId}/sign`, { signature: PNG, confirmed: true, preview_token: preview.token })
              .its("body.status")
              .should("eq", "signed"),
          );
        };
        confirmSigningOnPhone(key);
        onPhone(key, "GET", `/tasks/${task.id}`).then(({ body: started }) => {
          const recordId = started.handover_record_id;
          step("The customer signs the handover record, which wrongly records the samples as solid");
          recordAndSign(recordId, "solid", 1);

          step("Staff correct the signed record on the phone, record the samples again and the customer signs the correction");
          onPhone(key, "GET", `/handover-records/${recordId}`).its("body.can_correct").should("eq", true);
          onPhone(key, "POST", `/handover-records/${recordId}/correct`).then(({ status, body: correction }) => {
            expect(status).to.eq(200);
            expect(correction.status).to.eq("draft");
            expect(correction.corrected_record.id).to.eq(recordId);
            expect(correction.samples.map((line) => [line.physical_state_code, line.actual_count, line.packaging_type])).to.deep.equal(
              request.samples.map(() => ["solid", 1, "Bottle"]),
            );
            recordAndSign(correction.id, "liquid", 2);

            step("The web shows the signed correction naming the record it corrects, which stays signed and unchanged");
            cy.signInAs("sample_delivery_staff");
            openMenu(MENU.laboratory, MENU.samples, MENU.handoverRecords);
            openRow(correction.code);
            cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Signed");
            cy.get(".o_field_widget[name=corrected_record_id]").should("contain", correction.corrected_record.code);
            cy.get(".o_field_widget[name=corrected_record_id] a").click();
            cy.get(".o_field_widget[name=correction_id]").should("contain", correction.code);
            cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Signed");
            cy.readRecord({ model: "medilab.handover.record", id: recordId }, ["sample_ids"]).then(({ sample_ids }) =>
              callAs(STAFF, "medilab.handover.record.sample", "read", [sample_ids, ["physical_state"]]).should((lines) =>
                expect(lines.map((line) => line.physical_state)).to.deep.equal(request.samples.map(() => "solid")),
              ),
            );
            cy.get(".o_statusbar_buttons button[name=action_correct]").should("not.exist");

            step("Back at the laboratory, the arrival receives the samples as the correction records them");
            onPhone(key, "POST", `/tasks/${task.id}/samples-arrived`, { storage_location: "Tủ lạnh 2" }).its("status").should("eq", 200);
            for (const each of request.samples) {
              cy.readRecord(each, ["status", "physical_state", "received_count"]).should("include", {
                status: "received",
                physical_state: "liquid",
                received_count: 2,
              });
            }
            onPhone(key, "GET", `/handover-records/${correction.id}`).its("body.can_correct").should("eq", false);
          });
        });
      });
    });
  });

  it("TC-F16-01 shows a planned collection task on the staff's schedule and to-do list, and reminds them before it starts", () => {
    // Sales agree a collection at the first time from 10 minutes on that the staff are free to travel to, inside the
    // reminder lead, and staff take its task.
    freeAppointment(10).then((appointment) => {
      reminderLeadTo(appointment);
      return orderCollectionTask({ appointment }).then((ordered) => ({ ...ordered, appointment }));
    }).then(({ request, task, appointment }) => {
      callAs(STAFF, "medilab.task", "action_claim", [[task.id]]).then(() => {
        cy.signInAs("sample_delivery_staff");
        cy.visit("/odoo/my-tasks");
        search(task.name);
        cy.contains("td[name=document_ref_code] button", request.code).should("be.visible");
        cy.visit("/odoo/calendar");
        showWeekOf(appointment);
        cy.contains(".fc-event", task.name).should("exist");

        refAs("demo.administrator", "sol_laboratory.ir_cron_notifications_remind").then(({ id }) =>
          callAs("demo.administrator", "ir.cron", "method_direct_trigger", [[id]]),
        );
        callAs("demo.administrator", "mail.message", "search_count", [
          [
            ["model", "=", "medilab.task"],
            ["res_id", "=", task.id],
            ["subtype_id.code", "=", "task.reminder"],
            ["notification_ids.res_partner_id.user_ids.login", "=", STAFF],
          ],
        ]).should("eq", 1);
        restoreReminderLead();
      });
    });
  });

  it("TC-WF02-A3 hands a sample tested by two departments to both, and each records its own receipt", () => {
    staffRequest({ samples: [[PARAMETERS.lead, PARAMETERS.coliforms]] }).then(({ samples: [sample] }) => {
      step("Staff receive a sample that two departments test and hand it over to both");
      receive(sample);
      handOver(sample);
      step("Chemistry scans the label");
      cy.signInAs("head_of_chemistry");
      scanned(sample.code);
      step("Microbiology scans the label");
      cy.signInAs("microbiology_tester");
      scanned(sample.code);
      step("The sample shows a handover to each department, with who received it");
      cy.signInAs("sample_delivery_staff");
      cy.openRecord(sample);
      openTab("handovers");
      cy.get(".o_field_widget[name=handover_ids] .o_data_row").should("have.length", 2);
      for (const [department, person] of [
        ["Chemistry", "sol_demo.demo_person_head_of_chemistry"],
        ["Microbiology", "sol_demo.demo_person_microbiology_tester"],
      ]) {
        refAs("demo.administrator", person)
          .then(({ id }) => callAs("demo.administrator", "medilab.person", "read", [[id], ["name"]]))
          .then(([{ name }]) => cy.contains(".o_field_widget[name=handover_ids] .o_data_row", department).should("contain", name));
      }
    });
  });

  it("TC-WF02-A4 puts an insufficient sample on hold until more is collected", () => {
    orderRequest().then((request) => {
      const [sample] = request.samples;
      step("Staff find the sample insufficient, which puts it on hold");
      receive(sample, "insufficient", "Chỉ có 50 ml.");
      // An insufficient sample is held before any receipt.
      callAs(STAFF, "medilab.sample", "read", [[sample.id], ["status", "received_at"]]).its("0").should("deep.include", { status: "on_hold", received_at: false });
      callAs(STAFF, "medilab.test.request", "read", [[request.id], ["status"]]).its("0.status").should("eq", "confirmed");
      step("The head of department is told");
      callAs("demo.administrator", "mail.message", "search_count", [
        [
          ["model", "=", "medilab.sample"],
          ["res_id", "=", sample.id],
          ["notification_ids.res_partner_id.user_ids.login", "=", "demo.head_of_chemistry"],
        ],
      ]).should("eq", 1);
      step("The head asks for the sample to be collected again");
      cy.signInAs("head_of_chemistry");
      cy.openRecord(sample);
      cy.get(".o_statusbar_buttons button[name=action_request_recollection]").click();
      cy.contains(".modal", "Queue a new collection task for this sample?").should("be.visible");
      cy.get(".modal .modal-footer .btn-primary").click();
      cy.get(".o_field_widget[name=recollection_requested_at]").invoke("text").should("match", /\d/);
      refAs("demo.administrator", "sol_demo.demo_person_head_of_chemistry").then((head) =>
        cy.readRecord(sample, ["recollection_requested_by_id"]).its("recollection_requested_by_id.0").should("eq", head.id),
      );

      step("Staff collect more sample, which is received");
      collectAgain(sample);
      cy.readRecord(sample, ["status"]).its("status").should("eq", "received");
      cy.readRecord(request, ["status"]).its("status").should("eq", "sample_received");
      testingTasks(sample).should("have.length", 0);
      handOver(sample);

      step("The head of department scans the label, which queues the sample's testing task");
      cy.signInAs("head_of_chemistry");
      scanned(sample.code);
      testingTasks(sample).should("have.length", 1);
    });
  });

  it("TC-WF02-A5 corrects a signed handover record with a new record and keeps the old one", () => {
    staffRequest().then((request) => {
      const [sample] = request.samples;
      receive(sample);
      step("A handover record with the wrong packaging is signed");
      signedRecord(request, sample, "jar").then((wrong) => {
        cy.signInAs("sample_delivery_staff");
        step("Staff record the correction on a new handover record, which the customer signs");
        fillHandoverRecord(request, sample, { listed: false }).then((correction) => {
          signShown(correction.id, PNG);
          cy.readRecord(correction, ["status"]).its("status").should("eq", "signed");
        });
        step("The wrong record stays signed and unchanged");
        cy.readRecord(wrong, ["status", "sample_ids"]).then((read) => {
          expect(read.status).to.equal("signed");
          cy.readRecord({ model: "medilab.handover.record.sample", id: read.sample_ids[0] }, ["packaging_type_id"]).its("packaging_type_id.1").should("eq", "Jar");
        });
      });
    });
  });

  it("TC-WF02-E1 rejects an unusable sample with its condition note and opens no testing task", () => {
    const note = "Chai bị nứt, mẫu bị rò rỉ.";
    orderRequest().then((request) => {
      const [sample] = request.samples;
      step("Sample delivery staff find the sample unusable");
      cy.signInAs("sample_delivery_staff");
      // The condition is decided first; an unusable one offers rejecting the sample, never receiving it.
      receiveOnForm(sample, "Unusable");
      cy.contains(".o_statusbar_buttons button", "Receive").should("not.exist");
      cy.contains(".o_statusbar_buttons button", "Reject").should("be.visible");
      step("Rejecting without saying why is refused");
      refAs(STAFF, BOTTLE).then(({ id }) =>
        callRefused("medilab.sample", "action_receive", [[sample.id], 1, id, "unusable"])
          .should("eq", "Enter why the sample cannot be tested."),
      );
      cy.readRecord(sample, ["status"]).its("status").should("eq", "expected");
      step("Staff note why and reject the sample, which gets no testing task");
      cy.get(".o_field_widget[name=condition_note] textarea").type(note);
      cy.get(".o_statusbar_buttons button[name=action_receive_entered]").click();
      cy.contains(".modal", "Reject this unusable sample and cancel its tests?").should("be.visible");
      cy.readRecord(sample, ["status"]).its("status").should("eq", "expected");
      cy.get(".modal .modal-footer .btn-primary").click();
      cy.get(".o_statusbar_buttons button[name=action_receive_entered]").should("not.exist");
      cy.readRecord(sample, ["status", "condition_note", "received_at"]).should((read) => {
        expect(read.status).to.equal("rejected");
        expect(read.condition_note).to.equal(note);
        expect(read.received_at, "received").to.equal(false);
      });
      cy.readRecord(request, ["status"]).its("status").should("eq", "confirmed");
      testingTasks(sample).should("be.empty");
    });
  });

  it("TC-WF02-E2 refuses a label scanned by a person outside the department that tests the sample", () => {
    staffRequest().then(({ samples: [sample] }) => {
      step("Staff receive the sample for Chemistry");
      receive(sample);
      handOver(sample);
      step("Sample delivery staff, outside Chemistry, scan its label and are refused");
      cy.signInAs("sample_delivery_staff");
      cy.expectRefusal({
        read: () => cy.readRecord(sample, ["handover_ids"]).then(({ handover_ids }) => cy.readRecord({ model: "medilab.sample.handover", id: handover_ids[0] }, ["received_at"])),
        action: () => scanLabel(sample.code),
        message: `${sample.code} has no handover to Sample reception.`,
      });
    });
  });

  it("TC-WF02-E4 does not let anyone edit a signed handover record", () => {
    staffRequest().then((request) => {
      const [sample] = request.samples;
      receive(sample);
      step("The customer signs the handover record");
      signedRecord(request, sample).then((record) => {
        cy.signInAs("sample_delivery_staff");
        step("Its fields are read-only, and changing it is refused");
        cy.openRecord(record);
        cy.get(".o_field_widget[name=handed_over_by_name]").should("have.class", "o_readonly_modifier");
        cy.get(".o_field_widget[name=sample_ids]").should("have.class", "o_readonly_modifier");
        callRefused("medilab.handover.record", "write", [[record.id], { handed_over_by_name: "Người khác" }]).should(
          "eq",
          "A signed handover record cannot be changed. Create a new record instead.",
        );
      });
    });
  });

  it("TC-WF02-E5 asks again for a sample whose delivery to the subcontractor failed; it keeps its tests and gets no new testing task", () => {
    sentDispatch("lead").then(({ test, dispatch }) => {
      // The carrier could not deliver it.
      step("The delivery to the subcontractor fails and the dispatch is cancelled");
      callAs(HEAD, "medilab.subcontract.dispatch", "action_cancel", [[dispatch.id]]);
      callAs(HEAD, "medilab.sample.test", "read", [[test.id], ["sample_id"]]).then(([read]) => {
        const sample = { model: "medilab.sample", id: read.sample_id[0], code: test.code };
        testingTasks(sample).then((before) => {
          step("The head asks for the sample again, which goes on hold with its tests");
          cy.signInAs("head_of_chemistry");
          cy.openRecord(sample);
          cy.get(".o_statusbar_buttons button[name=action_request_recollection]").click();
          cy.get(".modal .modal-footer .btn-primary").click();
          cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "On Hold");
          cy.readRecord(sample, ["test_ids"]).its("test_ids").should("deep.equal", [test.id]);

          step("Staff collect it again; it keeps its code and testing tasks");
          collectAgain(sample);
          cy.readRecord(sample, ["status", "code"]).should("deep.include", { status: "testing", code: sample.code });
          testingTasks(sample).should((after) => expect(after.map((task) => task.id)).to.deep.equal(before.map((task) => task.id)));
        });
      });
    });
  });

  it("TC-WF02-E6 records extra samples on the handover the customer confirms, adding no test and changing no order", () => {
    orderRequest().then((request) => {
      const [sample] = request.samples;
      callAs(SALES, "sale.order", "search_read", [[["test_request_id", "=", request.id]]], { fields: ["order_line", "amount_total"] }).then(([before]) => {
        step("Staff record two samples, one more than expected, and their packaging on the handover record");
        cy.signInAs("sample_delivery_staff");
        cy.readRecord(sample, ["test_ids"]).then(({ test_ids: tests }) => {
          fillHandoverRecord(request, sample, { actual: 2, packaging: "Jar" }).then((record) => {
            cy.get(".o_field_widget[name=sample_ids] .o_data_row td[name=extra_count]").should("have.text", "1");
            step("The customer signs, confirming the extra sample");
            signShown(record.id, PNG);
            cy.readRecord(record, ["sample_ids"]).then(({ sample_ids: [line] }) =>
              cy
                .readRecord({ model: "medilab.handover.record.sample", id: line }, ["expected_count", "actual_count", "extra_count", "packaging_type_id"])
                .should((read) => {
                  expect(read).to.include({ expected_count: 1, actual_count: 2, extra_count: 1 });
                  expect(read.packaging_type_id[1], "packaging").to.equal("Jar");
                }),
            );
          });
          step("No test is added, and the order is unchanged");
          cy.readRecord(sample, ["test_ids"]).its("test_ids").should("deep.equal", tests);
          callAs(SALES, "sale.order", "read", [[before.id], ["order_line", "amount_total"]]).its("0").should("deep.equal", before);
        });
      });
    });
  });

  it("TC-WF02-E7 keeps a sample not handed over expected until another collection records it on a record of its own", () => {
    staffRequest({ samples: [[PARAMETERS.lead], [PARAMETERS.lead]] }).then((request) => {
      const [first, second] = request.samples;
      step("The first sample is handed over on a signed record");
      signedRecord(request, first);
      step("The second sample, not handed over, stays expected");
      cy.signInAs("sample_delivery_staff");
      cy.readRecord(second, ["status", "handover_line_ids"]).should("deep.include", { status: "expected", handover_line_ids: [] });

      step("A later collection records it on a handover record of its own");
      fillHandoverRecord(request, second).then((later) => {
        signShown(later.id, PNG);
        cy.readRecord(second, ["handover_line_ids"]).its("handover_line_ids").should("have.length", 1);
        cy.readRecord(first, ["handover_line_ids"]).its("handover_line_ids").should("have.length", 1);
      });
    });
  });

  it("TC-WF02-E8 lists a sample handed over short on the next handover record, even once received, until the rest is handed over", () => {
    // Lead and coliforms are sampled in two bottles: an acidified one and a sterile one.
    orderRequest({ lines: [[PARAMETERS.lead, 1], [PARAMETERS.coliforms, 1]] }).then((request) => {
      const [sample] = request.samples;
      step("The customer hands over one of the two expected bottles and signs the record");
      draftRecord(request, sample).then((id) => {
        callAs(STAFF, "medilab.handover.record", "read", [[id], ["sample_ids"]]).then(([{ sample_ids: [line] }]) =>
          callAs(STAFF, "medilab.handover.record.sample", "write", [[line], { actual_count: 1 }]),
        );
        signShown(id, PNG);
      });
      receive(sample);

      step("The received sample warns that one expected bottle is still missing");
      cy.signInAs("sample_delivery_staff");
      cy.openRecord(sample);
      cy.get(".alert-warning .o_field_widget[name=missing_count]").should("have.text", "1");
      cy.openRecord(request);
      openTab("samples");
      cy.contains(".o_field_widget[name=sample_ids] .o_data_row", sample.code).find("td[name=missing_count]").should("have.text", "1");

      step("A new handover record of the request lists the sample, expecting only the missing bottle");
      newRecord("/odoo/handover-records");
      pick("request_id", request.code);
      cy.get(".o_field_widget[name=sample_ids] .o_data_row").should("have.length", 1).and("contain", sample.code);
      cy.get(".o_field_widget[name=sample_ids] .o_data_row td[name=expected_count]").should("have.text", "1");
      cy.get(".o_field_widget[name=handed_over_by_name] input").clear().type("Phạm Thị Hoa");
      pick("received_by_id", "Võ Văn Tài");
      cy.get(".o_field_widget[name=sample_ids] .o_data_row td[name=packaging_type_id]").click();
      pick("packaging_type_id", "Bottle");
      choose("physical_state", "Liquid");
      choose("condition", "Good");
      save();
      cy.location("pathname").then((path) => {
        step("Handing the missing bottle over clears the shortfall");
        signShown(Number(path.split("/").pop()), PNG);
        cy.readRecord(sample, ["status", "missing_count"]).should("deep.include", { status: "received", missing_count: 0 });
      });
    });
  });
});

describe("WF-02 feature acceptance criteria", () => {
  it("TC-F15-02 gives each sample its own lab code of the month", () => {
    staffRequest({ samples: [[PARAMETERS.lead], [PARAMETERS.lead]] }).then(({ samples }) => {
      expect(samples.map((sample) => sample.code)).to.satisfy((codes) => codes.every((code) => /^PTN\.\d{2}\.\d{2}\.\d{4}$/.test(code)));
      expect(new Set(samples.map((sample) => sample.code)).size).to.equal(2);
    });
  });

  it("TC-F15-03 shows testers only the lab code of a sample", () => {
    staffRequest().then(({ samples: [sample] }) => {
      receive(sample);
      cy.signInAs("tester");
      cy.openRecord(sample);
      cy.get(".o_field_widget[name=code]").should("contain", sample.code);
      cy.get(".o_field_widget[name=customer_sample_name]").should("not.exist");
      callRefused("medilab.sample", "read", [[sample.id], ["customer_sample_name"]]).should("contain", "customer_sample_name");
    });
  });

  it("TC-F16-02 stores the signature, time and device of a signed handover record and e-mails its PDF", () => {
    orderRequest().then((request) => {
      const [sample] = request.samples;
      receive(sample);
      // The customer signs on the phone of sample delivery staff, which MediLab records itself.
      draftRecord(request, sample).then((id) =>
        signedInPhone(STAFF).then((key) => {
          confirmSigningOnPhone(key);
          return onPhone(key, "GET", `/handover-records/${id}/preview`).then(({ body: preview }) =>
            onPhone(key, "POST", `/handover-records/${id}/sign`, { signature: PNG, confirmed: true, preview_token: preview.token }),
          ).then(({ body: signed }) => {
            cy.signInAs("sample_delivery_staff");
            cy.readRecord({ model: "medilab.handover.record", id }, ["signature_attachment_id", "signed_at", "signed_device_id", "attachment_id", "sent_at"]).should((read) => {
              expect(read.signature_attachment_id, "signature").to.be.an("array");
              expect(read.signed_at, "signed at").to.be.a("string");
              expect(read.signed_device_id[1], "device").to.equal(signed.signed_device);
              expect(read.attachment_id, "PDF").to.be.an("array");
              expect(read.sent_at, "e-mailed").to.be.a("string");
            });
            step("The signed record shows both signatures and downloads its PDF, whose file never opens");
            cy.openRecord({ model: "medilab.handover.record", id });
            cy.get(".o_field_widget[name=signature_image] img").should("be.visible");
            cy.get(".o_field_widget[name=staff_signature_image] img").should("be.visible");
            cy.get(".o_field_widget[name=attachment_id]").should("contain", ".pdf").find("a").should("not.exist");
            cy.get(".o_form_statusbar button[name=action_download]").should("be.visible");
          });
        }),
      );
    });
  });

  it("TC-F16-02 stores the browser and its platform of a handover record signed on the web", () => {
    staffRequest().then((request) => {
      const [sample] = request.samples;
      receive(sample);
      draftRecord(request, sample).then((id) => {
        cy.signInAs("sample_delivery_staff");
        // Staff enter their signing code first, so the button opens the customer's signing screen.
        cy.task("signingCode", { login: STAFF }, { log: false }).then((code) =>
          call("medilab.signing.confirmation", "create", [{ code }]).then((step) => call("medilab.signing.confirmation", "action_confirm", [[step]])),
        );
        cy.openRecord({ model: "medilab.handover.record", id });
        cy.get(".o_statusbar_buttons button[name=action_open_customer_signing]").click();
        cy.get(".modal iframe")
          .its("0.contentWindow")
          .should((viewer) => {
            expect(viewer.PDFViewerApplication?.pagesCount, "PDF pages").to.be.greaterThan(0);
            expect(viewer.document.querySelector(".pdfViewer .page canvas")?.width, "rendered PDF page").to.be.greaterThan(0);
          })
          .then((viewer) => {
            const container = viewer.document.getElementById("viewerContainer");
            container.scrollTop = container.scrollHeight;
            container.dispatchEvent(new viewer.Event("scroll", { bubbles: true }));
          });
        cy.get(".modal .o_field_widget[name=signature] .o_signature").click();
        cy.get(".modal:visible")
          .last()
          .within(() => {
            cy.contains("button, a", "Load").click();
            cy.get("input[type=file]").selectFile("cypress/fixtures/signature.png", { force: true });
            cy.contains("button", "Adopt & Sign").click();
          });
        cy.get(".modal button[name=action_confirm]").click();
        cy.get(".modal").should("not.exist");
        cy.get(".o_field_widget[name=signed_browser]").invoke("text").should("match", /\S+ \S+ \(.+\)/);
        cy.get(".o_field_widget[name=signed_device_id]").should("not.exist");
        cy.readRecord({ model: "medilab.handover.record", id }, ["status", "signed_device_id"]).should((read) => {
          expect(read.status, "status").to.equal("signed");
          expect(read.signed_device_id, "phone").to.equal(false);
        });
      });
    });
  });

  it("TC-F17-01 checks the condition first, records a good sample as received with its time, amount and storage, and queues one testing task per sample test", () => {
    // A stored UTC time in milliseconds.
    const time = (stored) => Date.parse(`${stored.replace(" ", "T")}Z`);
    staffRequest({ samples: [[PARAMETERS.lead, PARAMETERS.coliforms]] }).then((request) => {
      const [sample] = request.samples;
      step("Receiving the sample before its packaging is entered is refused");
      cy.signInAs("sample_delivery_staff");
      cy.openRecord(sample);
      cy.get(".o_statusbar_buttons button[name=action_receive_entered]").click();
      cy.get(".o_field_widget[name=packaging_type_id].o_field_invalid").should("be.visible");
      callRefused("medilab.sample", "action_receive_entered", [[sample.id]]).should(
        "eq",
        `Enter the number of physical samples received and their packaging for ${sample.code}.`,
      );
      cy.readRecord(sample, ["status", "condition", "received_at"]).should("include", { status: "expected", condition: false, received_at: false });

      step("Staff find the sample in good condition, which offers receiving it, and record its receipt");
      cy.readRecord(sample, ["write_date", "test_ids"]).then((expected) => {
        fillReceipt("Good");
        cy.contains(".o_statusbar_buttons button", "Reject").should("not.exist");
        cy.contains(".o_statusbar_buttons button", "Put On Hold").should("not.exist");
        cy.contains(".o_statusbar_buttons button", "Receive").should("be.visible");
        cy.get(".o_statusbar_buttons button[name=action_receive_entered]").click();
        cy.get(".o_statusbar_buttons button[name=action_receive_entered]").should("not.exist");
        refAs(STAFF, "sol_demo.demo_person_sample_delivery_staff").then((staff) =>
          cy.readRecord(sample, ["status", "condition", "received_at", "received_by_id", "received_count", "packaging_type_id", "storage_location", "write_date"]).should((read) => {
            expect(read).to.include({ status: "received", condition: "good", received_count: 1, storage_location: "Tủ lạnh 2" });
            expect(read.packaging_type_id[1], "packaging").to.equal("Bottle");
            expect(time(read.received_at), "received at").to.be.within(time(expected.write_date), time(read.write_date) + 60000);
            expect(read.received_by_id[0], "received by").to.equal(staff.id);
          }),
        );
        cy.readRecord(request, ["status"]).its("status").should("eq", "sample_received");
        // The receipt alone queues nothing; a department's tasks follow its scan of the label.
        testingTasks(sample).should("be.empty");

        step("Each department that tests the sample scans its label, which queues one testing task per sample test");
        handOver(sample);
        cy.signInAs("head_of_chemistry");
        scanned(sample.code);
        cy.signInAs("microbiology_tester");
        scanned(sample.code);
        expect(expected.test_ids, "sample tests").to.have.length(2);
        refAs(STAFF, "sol_demo.demo_hr_department_chemistry").then((chemistry) =>
          refAs(STAFF, "sol_demo.demo_hr_department_microbiology").then((microbiology) =>
            testingTasks(sample).should((tasks) => {
              expect(tasks.map((task) => task.document_id), "sample tests of the tasks").to.have.members(expected.test_ids);
              expect(tasks.map((task) => task.status)).to.deep.equal(["open", "open"]);
              expect(tasks.map((task) => task.department_id[0])).to.have.members([chemistry.id, microbiology.id]);
            }),
          ),
        );
      });
    });
  });

  it("TC-F17-03 refuses the label of a sample not yet received and the handover of a sample whose label was not printed", () => {
    staffRequest().then((request) => {
      const [sample] = request.samples;
      signedRecord(request, sample);
      cy.signInAs("sample_delivery_staff");
      step("Printing the label of an expected sample is refused");
      callRefused("medilab.test.request", "action_print_labels", [[request.id]]).should("contain", "only for a received sample");
      step("Handing over a received sample whose label was not printed is refused");
      receive(sample);
      refAs(STAFF, "sol_demo.demo_hr_department_chemistry").then(({ id }) =>
        callRefused("medilab.sample.handover", "hand_over", [[sample.id], id]).should("contain", "Print the label"),
      );
      cy.readRecord(sample, ["handover_ids"]).its("handover_ids").should("have.length", 0);
    });
  });

  it("TC-F17-02 prints a label with the lab code, request code, due date and QR code, never the customer", () => {
    staffRequest({ expectedDate: "2099-12-31" }).then((request) => {
      const [sample] = request.samples;
      signedRecord(request, sample);
      // A label prints only for a received sample.
      receive(sample);
      cy.signInAs("sample_delivery_staff");
      cy.request(`/report/html/sol_laboratory.report_sample_label/${sample.id}`)
        .its("body")
        .should((html) => {
          expect(html).to.contain(sample.code);
          expect(html).to.contain(request.code);
          expect(html).to.match(/Due<\/div>\s*<div[^>]*>[^<]*\d{4}/);
          expect(html).to.match(/<img[^>]+(barcode|qr)/i);
          expect(html).not.to.contain("Nước Uống Sạch");
          expect(html).not.to.contain("Nước đóng chai");
        });
    });
  });

});
