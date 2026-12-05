import { newRecord, openMenu, pick, save } from "../../../support/form";
import { MENU } from "../../../support/menus";
import { step } from "../../../support/steps";
import { callAs, portalPostAs, refAs } from "../../../support/odoo";
import { approveAsHead } from "../wf-04-result-approval/setup";
import {
  ACTIONS,
  ADMINISTRATOR,
  EXPIRED_SUBCONTRACTOR,
  PARAMETERS,
  TESTER,
  archivedSubcontractor,
  assignedTest,
  clearDrafts,
  inDays,
  openOutsource,
  outsourceDialog,
  outsourcedTest,
  receivedDispatch,
  reportedResult,
  sentDispatch,
  shownDate,
  suggestedTest,
} from "./setup";

const HEAD = "demo.head_of_department";
const DISPATCH = "medilab.subcontract.dispatch";
const SUBCONTRACT_DISPATCHES = "sol_laboratory.menu_subcontract_dispatch";
const NORTHERN_WAY = "Lead (Pb) – SMEWW 3120:2023 (Công ty TNHH Kiểm nghiệm Phương Bắc)";
const SAIGON_WAY = "Lead (Pb) – SMEWW 3120:2023 (Công ty TNHH Phân tích Sài Gòn)";
const SAME_METHOD_REASON = "Máy ICP-OES đang hiệu chuẩn lại; Phương Bắc thử chì cùng phương pháp ICP-OES khách hàng đã chấp nhận.";

// Records a test changes outside its own data, restored after it whatever its result.
let restore = [];

// A model method call in the browser's session that yields Odoo's answer, refused or not.
function answerOf(model, method, args, kwargs = {}) {
  return cy
    .request({ method: "POST", url: "/web/session/get_session_info", body: { jsonrpc: "2.0", method: "call", params: {} }, log: false })
    .its("body.result.user_context", { log: false })
    .then((context) =>
      cy.request({
        method: "POST",
        url: `/web/dataset/call_kw/${model}/${method}`,
        body: { jsonrpc: "2.0", method: "call", params: { model, method, args, kwargs: { ...kwargs, context } } },
        log: false,
      }),
    )
    .its("body");
}

// The record whose form the address shows.
function shownRecord(model) {
  return cy.location("pathname").then((path) => ({ model, id: Number(path.split("/").pop()) }));
}

// A date some working days (Monday to Friday) after another, as Odoo stores a date.
function workingDaysAfter(date, days) {
  const day = new Date(`${date}T00:00:00Z`);
  let left = days;
  while (left > 0) {
    day.setUTCDate(day.getUTCDate() + 1);
    if (![0, 6].includes(day.getUTCDay())) left -= 1;
  }
  return day.toISOString().slice(0, 10);
}

// The labels the open many2one drop-down offers, without its "Search More..." and create entries.
function offeredLabels() {
  return cy
    .get(".o-autocomplete--dropdown-menu")
    .should("be.visible")
    .find(".o-autocomplete--dropdown-item")
    .then(($items) =>
      Cypress._.map($items, (item) => item.innerText.trim()).filter((label) => label && !/^(Search more|Create|Start typing)/i.test(label)),
    );
}

// Types into a many2one field once Odoo answered the search, so what the drop-down offers is the answer to it.
function searchMany2one(field, model, text) {
  cy.intercept("POST", `/web/dataset/call_kw/${model}/*`).as(`${field}Search`);
  cy.get(`.o_field_widget[name=${field}] input`).clear().type(text);
  cy.wait(`@${field}Search`);
}

// Sets a date field of the edited form, as the English back office shows a date.
function setDate(field, date) {
  cy.get(`.o_field_widget[name=${field}]`).click();
  cy.get(`.o_field_widget[name=${field}] input`).clear().type(`${shownDate(date)}{enter}`);
}

// The person sample delivery staff sign in as, set as the draft dispatch's carrier.
function carriedByStaff(dispatch) {
  return refAs(HEAD, "sol_demo.demo_person_sample_delivery_staff").then((courier) =>
    callAs(HEAD, DISPATCH, "write", [[dispatch.id], { courier_id: courier.id }]),
  );
}

// The sample test the head of department outsources through the dialog, and the dispatch it joins.
function outsource(test) {
  return outsourceDialog(test)
    .then((wizard) => callAs(HEAD, "medilab.sample.test.outsource", "action_outsource", [[wizard]]))
    .then((action) => ({ model: DISPATCH, id: action.res_id }));
}

// The messages that notified the customer of the test's request.
function customerMessages(test) {
  return callAs(ADMINISTRATOR, "medilab.sample.test", "read", [[test.id], ["sample_id"]])
    .then(([{ sample_id: [sampleId] }]) => callAs(ADMINISTRATOR, "medilab.sample", "read", [[sampleId], ["request_id"]]))
    .then(([{ request_id: [requestId] }]) => callAs(ADMINISTRATOR, "medilab.test.request", "read", [[requestId], ["customer_id"]]))
    .then(([{ customer_id: [customerId] }]) => callAs(ADMINISTRATOR, "medilab.customer", "read", [[customerId], ["partner_id"]]))
    .then(([{ partner_id: [partnerId] }]) =>
      callAs(ADMINISTRATOR, "mail.message", "search_count", [[["notification_ids.res_partner_id.commercial_partner_id", "=", partnerId]]]),
    );
}

describe("WF-05 manual test cases", () => {
  afterEach(() => {
    const pending = restore;
    restore = [];
    pending.reverse().forEach((undo) => undo());
  });

  it("MTC-WF05-003 offers only subcontracted ways with the test's parameter and method and a choosable subcontractor", () => {
    clearDrafts();
    // Both subcontractors' ways use the accepted method and apply to surface water, including the expired accreditation.
    assignedTest("lead", {
      accepted: PARAMETERS.lead.way,
      sample: { sampleType: "sol_demo.demo_sample_type_surface_water", state: "liquid" },
    }).then((test) => {
      step("The head of department opens the suggested lead test");
      cy.signInAs("head_of_department");
      cy.readRecord(test, ["outsourcing_suggested"]).its("outsourcing_suggested").should("eq", true);
      cy.openRecord(test);
      step("The Way of Testing list of the outsource dialog offers only Phương Bắc's lead way");
      openOutsource().within(() => {
        cy.intercept("POST", "/web/dataset/call_kw/medilab.parameter.method/*").as("ways");
        cy.get(".o_field_widget[name=parameter_method_id] input").clear().type("{downArrow}");
        cy.wait("@ways");
      });
      offeredLabels().should((labels) => {
        expect(labels, "ways of testing offered").to.deep.equal([NORTHERN_WAY, SAIGON_WAY]);
      });
      cy.get(".o_field_widget[name=parameter_method_id] input").type("{esc}");
      cy.get(".modal-header").click();
      cy.get(".ui-menu-item-wrapper").should("not.exist");
      cy.get(".modal:visible .modal-footer").contains("button", "Discard").click();
      cy.get(".modal").should("not.exist");

      // A subcontractor's contract governs it; its accreditation expiry is kept for the record and checked by nothing.
      step("A new dispatch offers subcontractors in use whatever their accreditation expiry, and no archived one");
      openMenu(MENU.laboratory, MENU.schedule, SUBCONTRACT_DISPATCHES);
      cy.get(".o_list_button_add").click();
      cy.get(".o_form_view .o_field_widget[name=subcontractor_id] input").should("be.visible");
      for (const [name, text] of [
        ["Công ty CP Phân tích Duyên Hải", "Duyên Hải"],
        ["Công ty TNHH Kiểm nghiệm Phương Bắc", "Phương Bắc"],
      ]) {
        searchMany2one("subcontractor_id", "medilab.subcontractor", text);
        cy.get(".o-autocomplete--dropdown-menu").should("contain", name);
      }
      searchMany2one("subcontractor_id", "medilab.subcontractor", "Mekong");
      cy.get(".o-autocomplete--dropdown-menu").should("not.contain", "Công ty TNHH Kiểm nghiệm Thực phẩm Mekong");
      cy.get(".o_form_button_cancel").click();
      cy.get(".o_list_view").should("be.visible");
    });
    refAs(ADMINISTRATOR, EXPIRED_SUBCONTRACTOR).then((coastal) =>
      callAs(ADMINISTRATOR, "medilab.subcontractor", "read", [[coastal.id], ["accreditation_expiry"]]).its("0.accreditation_expiry").should((expiry) => expect(expiry < inDays(0), "the accreditation expiry has passed").to.be.true),
    );
    archivedSubcontractor().should("exist");
  });

  it("MTC-WF05-012 sends a dispatch with a computed, an entered and a same-day expected date, and refuses one before the date sent", () => {
    const today = inDays(0);
    step("Empty: the expected date is the date sent plus the longest turnaround");
    outsourcedTest().then(({ dispatch }) => {
      carriedByStaff(dispatch);
      refAs(ADMINISTRATOR, PARAMETERS.lead.way).then((way) =>
        callAs(ADMINISTRATOR, "medilab.parameter.method", "read", [[way.id], ["turnaround_days"]]).then(([{ turnaround_days: days }]) => {
          cy.signInAs("head_of_department");
          cy.openRecord(dispatch);
          cy.get(".o_field_widget[name=expected_date] input").should("have.value", "");
          cy.sendRecord();
          cy.readRecord(dispatch, ["status", "sent_date", "expected_date"]).should((read) => {
            expect(read.status).to.equal("sent");
            expect(read.sent_date).to.equal(today);
            expect(read.expected_date, `sent date plus ${days} working days`).to.equal(workingDaysAfter(today, days));
          });
        }),
      );
    });
    step("Entered: the dispatch keeps the expected date entered");
    outsourcedTest().then(({ dispatch }) => {
      carriedByStaff(dispatch);
      cy.openRecord(dispatch);
      setDate("expected_date", inDays(7));
      save();
      cy.sendRecord();
      cy.readRecord(dispatch, ["status", "expected_date"]).should((read) => {
        expect(read.status).to.equal("sent");
        expect(read.expected_date).to.equal(inDays(7));
      });
    });
    step("Yesterday: sending is refused and the dispatch stays a draft; today: it is sent");
    outsourcedTest().then(({ dispatch }) => {
      carriedByStaff(dispatch);
      cy.openRecord(dispatch);
      setDate("expected_date", inDays(-1));
      save();
      cy.readRecord(dispatch, ["code"]).then(({ code }) =>
        cy.expectRefusal({
          read: () => cy.readRecord(dispatch, ["status", "sent_date", "expected_date", "write_date"]),
          action: () => cy.sendRecord(),
          message: `Enter when the results of ${code} are expected back, not before it is sent.`,
        }),
      );
      cy.readRecord(dispatch, ["status"]).its("status").should("eq", "draft");
      cy.get(".o_error_dialog .btn-close").click();
      cy.openRecord(dispatch);
      setDate("expected_date", today);
      save();
      cy.sendRecord();
      cy.readRecord(dispatch, ["status", "sent_date", "expected_date"]).should((read) => {
        expect(read.status).to.equal("sent");
        expect(read.expected_date).to.equal(read.sent_date);
      });
    });
  });

  it("MTC-WF05-013 refuses to send a dispatch without sample tests", () => {
    step("The head of department creates a dispatch to Phương Bắc carried by Võ Văn Tài without sample tests");
    cy.signInAs("head_of_department");
    newRecord("/odoo/subcontract-dispatches");
    pick("subcontractor_id", "Phương Bắc");
    pick("courier_id", "Võ Văn Tài");
    save();
    shownRecord(DISPATCH).then((dispatch) => {
      restore.push(() => callAs(HEAD, DISPATCH, "action_cancel", [[dispatch.id]]));
      cy.readRecord(dispatch, ["code", "status"]).then((read) => {
        expect(read.code, "code from the sequence").to.match(/^PGTP\.\d{4}\.\d+$/);
        expect(read.status).to.equal("draft");
        cy.get(".o_field_widget[name=code]").should("contain", read.code);
        step("Sending it is refused");
        cy.expectRefusal({
          read: () => cy.readRecord(dispatch, ["status", "sent_date", "write_date"]),
          action: () => cy.sendRecord(),
          message: `Add the sample tests to ${read.code} before sending it.`,
        });
      });
    });
  });

  it("MTC-WF05-014 stops a dispatch being sent while the subcontractor's default contact person is archived", () => {
    // Nguyễn Thị Lan signs in as demo.subcontractor, and Odoo archives no contact of an active user, so the test makes
    // another person Phương Bắc's default contact and archives that person.
    const contactName = `Người liên hệ ${Date.now()}`;
    outsourcedTest().then(({ dispatch }) => {
      carriedByStaff(dispatch);
      refAs(ADMINISTRATOR, PARAMETERS.lead.way)
        .then((way) => callAs(ADMINISTRATOR, "medilab.parameter.method", "read", [[way.id], ["subcontractor_id"]]))
        .then(([way]) => callAs(ADMINISTRATOR, "medilab.subcontractor", "read", [[way.subcontractor_id[0]], ["name", "contact_person_id", "partner_id"]]))
        .then(([northern]) => {
          restore.push(() => callAs(ADMINISTRATOR, "medilab.subcontractor", "write", [[northern.id], { contact_person_id: northern.contact_person_id[0] }]));
          step("The administrator archives Phương Bắc's default contact person");
          callAs(ADMINISTRATOR, "res.partner", "create", [{ name: contactName, parent_id: northern.partner_id[0], is_company: false }]).then((contact) => {
            callAs(ADMINISTRATOR, "medilab.subcontractor", "write", [[northern.id], { contact_person_id: contact }]);
            callAs(ADMINISTRATOR, "res.partner", "action_archive", [[contact]]);
          });
          step("The draft dispatch warns, and sending it is refused");
          cy.signInAs("head_of_department");
          cy.openRecord(dispatch);
          cy.get(".o_form_view .alert-warning").should(
            "contain.text",
            "The subcontractor's default contact person is archived: choose another on the subcontractor before sending the dispatch.",
          );
          cy.readRecord(dispatch, ["code"]).then(({ code }) =>
            cy.expectRefusal({
              read: () => cy.readRecord(dispatch, ["status", "sent_date", "write_date"]),
              action: () => cy.sendRecord(),
              message: `The default contact person of ${northern.name} is archived. Choose another before sending ${code}.`,
            }),
          );
          cy.readRecord(dispatch, ["status"]).its("status").should("eq", "draft");
          step("Once another default contact person is chosen, the dispatch is sent");
          callAs(ADMINISTRATOR, "medilab.subcontractor", "write", [[northern.id], { contact_person_id: northern.contact_person_id[0] }]);
          cy.openRecord(dispatch);
          cy.get(".o_form_view .alert-warning").should("not.exist");
          cy.sendRecord();
          cy.readRecord(dispatch, ["status"]).its("status").should("eq", "sent");
        });
    });
  });

  it("MTC-WF05-015 keeps a sent dispatch fixed and shows sent and received dispatches, not drafts, on the outsourcing schedule", () => {
    sentDispatch().then((sent) =>
      receivedDispatch().then((received) =>
        outsourcedTest().then((draft) => {
          step("The sent dispatch's subcontractor and sample tests are read-only, and only its sent actions are offered");
          cy.signInAs("head_of_department");
          cy.openRecord(sent.dispatch);
          cy.get(".o_field_widget[name=subcontractor_id]").should("have.class", "o_readonly_modifier").find("input").should("not.exist");
          cy.get(".o_notebook .nav-link[name=sample_tests]").click();
          cy.get(".o_field_widget[name=sample_test_ids]").should("have.class", "o_readonly_modifier");
          cy.get(".o_field_widget[name=sample_test_ids] .o_field_x2many_list_row_add").should("not.exist");
          cy.get(`${ACTIONS} button[name=action_send]`).should("not.exist");
          cy.contains(`${ACTIONS} button`, "Hand Over").should("not.exist");
          cy.contains(`${ACTIONS} button:visible`, "Mark Received").should("exist");
          cy.contains(`${ACTIONS} button:visible`, "Delivery Failed").should("exist");
          cy.contains(`${ACTIONS} button:visible`, "Cancel Dispatch").should("exist");

          step("The calendar of the outsourcing schedule shows the sent and received dispatches from sent to expected date");
          cy.intercept("POST", `/web/dataset/call_kw/${DISPATCH}/*search_read`).as("schedule");
          openMenu(MENU.laboratory, MENU.schedule, MENU.outsourcingSchedule);
          cy.get(".o_calendar_view").should("be.visible");
          cy.wait("@schedule").then(({ response }) => {
            const result = response.body.result;
            const records = Array.isArray(result) ? result : result.records;
            const ids = records.map((record) => record.id);
            expect(ids, "sent dispatch").to.include(sent.dispatch.id);
            expect(ids, "received dispatch").to.include(received.dispatch.id);
            expect(ids, "draft dispatch").not.to.include(draft.dispatch.id);
            const shown = records.find((record) => record.id === sent.dispatch.id);
            cy.readRecord(sent.dispatch, ["sent_date", "expected_date"]).should((read) => {
              expect(shown.sent_date, "starts on the date sent").to.equal(read.sent_date);
              expect(shown.expected_date, "ends on the expected date").to.equal(read.expected_date);
            });
          });

          step("Its list shows the sent and received dispatches and not the draft");
          cy.get(".o_switch_view.o_list").click();
          cy.get(".o_list_view").should("be.visible");
          for (const [dispatch, shown] of [
            [sent.dispatch, true],
            [received.dispatch, true],
            [draft.dispatch, false],
          ]) {
            cy.get(".o_data_row").should(shown ? "contain" : "not.contain", dispatch.code);
          }
        }),
      ),
    );
  });

  it("MTC-WF05-020 does not offer a sample test that a dispatch already holds, and refuses it in a second dispatch", () => {
    outsourcedTest().then(({ test }) => {
      step("A new Phương Bắc dispatch does not offer the test its draft dispatch holds");
      cy.signInAs("head_of_department");
      openMenu(MENU.laboratory, MENU.schedule, SUBCONTRACT_DISPATCHES);
      cy.get(".o_list_button_add").click();
      pick("subcontractor_id", "Phương Bắc");
      cy.get(".o_field_widget[name=sample_test_ids] .o_field_x2many_list_row_add button").click();
      cy.get(".modal:visible .o_searchview_input").type(test.code);
      cy.get(".o_searchview_autocomplete").should("contain", test.code);
      cy.intercept("POST", "/web/dataset/call_kw/medilab.sample.test/web_search_read").as("tests");
      cy.get(".modal:visible .o_searchview_input").type("{enter}");
      cy.wait("@tests");
      cy.get(".modal:visible .o_searchview_facet").should("contain", test.code);
      cy.get(".modal:visible .o_list_table").should("not.contain", test.code);
      cy.get(".modal:visible .btn-close").click();
      cy.get(".o_form_button_cancel:visible").last().click();
      cy.get(".o_list_view").should("be.visible");

      step("Saving a second dispatch with the test is refused");
      refAs(ADMINISTRATOR, PARAMETERS.lead.way)
        .then((way) => callAs(ADMINISTRATOR, "medilab.parameter.method", "read", [[way.id], ["subcontractor_id"]]))
        .then(([way]) =>
          answerOf(DISPATCH, "create", [{ subcontractor_id: way.subcontractor_id[0], sample_test_ids: [[6, 0, [test.id]]] }]).then((body) => {
            expect(body.error, "a second dispatch is refused").to.exist;
            expect(body.error.data.message).to.match(/^A sample test of PGTP\.\d{4}\.\d+ is already in another dispatch\.$/);
          }),
        );
      cy.readRecord(test, ["dispatch_ids"]).its("dispatch_ids").should("have.length", 1);
    });
  });

  it("MTC-WF05-022 needs a reason for a failed delivery, offered only on a sent dispatch to its carrier or the head", () => {
    sentDispatch().then((sent) =>
      outsourcedTest().then((draft) => {
        carriedByStaff(draft.dispatch);
        step("Sample delivery staff record a failed delivery without a reason");
        cy.signInAs("sample_delivery_staff");
        cy.openRecord(sent.dispatch);
        cy.contains(`${ACTIONS} button:visible`, "Delivery Failed").click();
        cy.get(".modal:visible").within(() => {
          cy.contains("button", "Record Failed Delivery").click();
          cy.get(".o_field_widget[name=reason].o_field_invalid").should("be.visible");
        });
        cy.readRecord(sent.dispatch, ["status"]).its("status").should("eq", "sent");
        step("A reason of only spaces is refused, and the dispatch stays sent");
        cy.get(".modal:visible .o_field_widget[name=reason] textarea").type("   ");
        cy.expectRefusal({
          read: () => cy.readRecord(sent.dispatch, ["status", "failure_reason", "write_date"]),
          action: () => cy.get(".modal:visible").contains("button", "Record Failed Delivery").click(),
          message: "Give the reason the delivery failed.",
        });
        cy.get(".o_error_dialog .btn-close").click();
        cy.get(".modal:visible .modal-footer").contains("button", "Discard").click();
        cy.readRecord(sent.dispatch, ["status"]).its("status").should("eq", "sent");

        step("A draft dispatch offers no failed delivery");
        cy.openRecord(draft.dispatch);
        cy.get(`${ACTIONS} button[name=action_send]`).should("not.exist");
        cy.contains(`${ACTIONS} button`, "Delivery Failed").should("not.exist");

        step("The head of department is offered a failed delivery on the sent dispatch");
        cy.signInAs("head_of_department");
        cy.openRecord(sent.dispatch);
        cy.contains(`${ACTIONS} button:visible`, "Delivery Failed").should("exist");

        step("A tester has no subcontract dispatches and cannot record a failed delivery");
        cy.signInAs("tester");
        openMenu(MENU.laboratory, MENU.schedule);
        cy.get(".o-dropdown--menu:visible").should("exist");
        cy.get(`[data-menu-xmlid="${SUBCONTRACT_DISPATCHES}"]`).should("not.exist");
        answerOf("medilab.subcontract.dispatch.failure", "create", [{ dispatch_id: sent.dispatch.id, reason: "Xe hỏng." }]).then((created) => {
          if (created.error) return;
          answerOf("medilab.subcontract.dispatch.failure", "action_confirm", [[created.result]]).its("error").should("exist");
        });
        callAs(HEAD, DISPATCH, "read", [[sent.dispatch.id], ["status"]]).its("0.status").should("eq", "sent");
      }),
    );
  });

  // The accreditation expiry is kept for the record; nothing checks it.
  it("MTC-WF05-024 still receives a sent dispatch after its subcontractor's accreditation expiry passes, and approves its result", () => {
    sentDispatch("chlorpyrifos").then(({ test, dispatch }) =>
      callAs(HEAD, DISPATCH, "read", [[dispatch.id], ["subcontractor_id"]]).then(([{ subcontractor_id: [southernId] }]) => {
        const southern = { model: "medilab.subcontractor", id: southernId };
        callAs(ADMINISTRATOR, "medilab.subcontractor", "read", [[southernId], ["accreditation_expiry"]]).then(([{ accreditation_expiry: expiry }]) =>
          restore.push(() => callAs(ADMINISTRATOR, "medilab.subcontractor", "write", [[southernId], { accreditation_expiry: expiry }])),
        );
        step("The administrator sets Trung tâm Phân tích Dư lượng Miền Nam's accreditation expiry to yesterday");
        cy.signInAs("administrator");
        cy.openRecord(southern);
        setDate("accreditation_expiry", inDays(-1));
        save();
        cy.readRecord(southern, ["accreditation_expiry"]).its("accreditation_expiry").should("eq", inDays(-1));

        step("The head of department marks the sent dispatch received");
        cy.signInAs("head_of_department");
        cy.openRecord(dispatch);
        cy.contains(`${ACTIONS} button:visible`, "Mark Received").click();
        cy.get(`${ACTIONS} button[name=action_receive]`).should("not.exist");
        cy.readRecord(dispatch, ["status"]).its("status").should("eq", "received");

        step("Its result is entered and approved");
        callAs(TESTER, "medilab.test.result", "create", [{ sample_test_id: test.id, value: 0.012 }]).then((resultId) => {
          callAs(TESTER, "medilab.test.result", "action_sign", [[resultId]]);
          approveAsHead(test, { model: "medilab.test.result", id: resultId });
        });
      }),
    );
  });

  it("MTC-WF05-030 outsources a test accepted in-house straight away to a subcontractor with the same method", () => {
    clearDrafts();
    // A due date far ahead leaves time for the in-house ICP-OES, so the scheduler suggests no outsourcing.
    assignedTest("lead", { days: 60, accepted: PARAMETERS.lead.sameMethod }).then((test) => {
      cy.signInAs("head_of_department");
      cy.readRecord(test, ["outsourcing_suggested", "accepted_method_id"]).then((before) => {
        expect(before.outsourcing_suggested, "no outsourcing suggestion").to.equal(false);
        customerMessages(test).as("customerMessages");
        step("The head of department outsources it straight away through Phương Bắc's way with the same method");
        cy.openRecord(test);
        openOutsource().within(() => {
          cy.get(".o_field_widget[name=parameter_method_id] input").should("have.value", NORTHERN_WAY);
          cy.get("[name=reason] textarea").type(SAME_METHOD_REASON);
          cy.get("button[name=action_outsource]").click();
        });
        cy.location("pathname").should("match", /medilab\.subcontract\.dispatch\/\d+$/);
        step("The test is outsourced to Phương Bắc with the reason, keeping its accepted way");
        cy.openRecord(test);
        cy.contains(".o_form_view .o_group", "Emergency Outsourcing").should("contain", SAME_METHOD_REASON);
        refAs(ADMINISTRATOR, PARAMETERS.lead.way).then((northern) =>
          cy.readRecord(test, ["status", "parameter_method_id", "accepted_method_id", "subcontractor_id", "emergency_outsource_reason"]).should((read) => {
            expect(read.status).to.equal("outsourced");
            expect(read.parameter_method_id[0]).to.equal(northern.id);
            expect(read.subcontractor_id[1]).to.equal("Công ty TNHH Kiểm nghiệm Phương Bắc");
            expect(read.emergency_outsource_reason).to.equal(SAME_METHOD_REASON);
            expect(read.accepted_method_id).to.deep.equal(before.accepted_method_id);
          }),
        );
        // Outsourcing tells the customer nothing.
        cy.get("@customerMessages").then((count) => customerMessages(test).should("eq", count));
      });
    });
  });

  it("MTC-WF05-031 never shows the outsourcing actions or dispatch menus to testers and sample delivery staff", () => {
    assignedTest("lead", { days: 30 }).then((assigned) =>
      sentDispatch().then(({ test: moved, dispatch }) => {
        callAs(HEAD, DISPATCH, "action_cancel", [[dispatch.id]]);
        callAs(HEAD, "medilab.sample.test", "read", [[moved.id], ["can_move_subcontractor", "outsourcing_suggested"]]).should((read) => {
          expect(read[0].can_move_subcontractor, "the head may move the test").to.equal(true);
        });
        callAs(HEAD, "medilab.sample.test", "read", [[assigned.id], ["outsourcing_suggested"]]).its("0.outsourcing_suggested").should("eq", false);
        for (const role of ["tester", "sample_delivery_staff"]) {
          step(`The ${role.replaceAll("_", " ")} sees neither Outsource nor Move to Another Subcontractor`);
          cy.signInAs(role);
          for (const test of [assigned, moved]) {
            cy.visit(`/odoo/medilab.sample.test/${test.id}`);
            cy.get(".o_form_view, .o_error_dialog, .o_view_nocontent").should("exist");
            cy.contains(`${ACTIONS} button`, "Outsource").should("not.exist");
            cy.contains(`${ACTIONS} button`, "Move to Another Subcontractor").should("not.exist");
          }
          step(`The ${role.replaceAll("_", " ")}'s Schedule menu has no subcontract dispatches or outsourcing schedule`);
          openMenu(MENU.laboratory, MENU.schedule);
          cy.get(".o-dropdown--menu:visible").should("exist");
          cy.get(`[data-menu-xmlid="${SUBCONTRACT_DISPATCHES}"]`).should("not.exist");
          cy.get(`[data-menu-xmlid="${MENU.outsourcingSchedule}"]`).should("not.exist");
        }
      }),
    );
  });

  it("MTC-WF05-037 accepts a decimal comma and a text result on the portal, and no second entry", () => {
    clearDrafts();
    suggestedTest().then((first) =>
      suggestedTest().then((second) =>
        outsource(first).then((dispatch) =>
          outsource(second).then((joined) => {
            expect(joined.id, "both tests in one dispatch").to.equal(dispatch.id);
            carriedByStaff(dispatch);
            callAs(HEAD, DISPATCH, "write", [[dispatch.id], { expected_date: inDays(7) }]);
            callAs(HEAD, DISPATCH, "action_send", [[dispatch.id]]);
            const page = `/my/dispatches/${dispatch.id}`;
            portalPostAs("demo.subcontractor", page, `${page}/receive`);
            callAs(HEAD, "medilab.sample.test", "read", [[second.id], ["unit_id"]]).then(([{ unit_id: unit }]) => {
              step("The subcontractor enters 0,008 for the first test");
              cy.signInAs("subcontractor");
              cy.visit(page);
              cy.contains("tr", first.code).within(() => {
                cy.get("input[name=value]").type("0,008");
                cy.get("button[type=submit]").click();
              });
              cy.contains("tr", first.code).should("contain", "Entered by Nguyễn Thị Lan");
              reportedResult(first).its("value").should("eq", 0.008);
              step("The subcontractor enters Not detected as the text of the second test");
              cy.contains("tr", second.code).within(() => {
                cy.get("input[name=value_text]").type("Not detected");
                cy.get("button[type=submit]").click();
              });
              cy.contains("tr", second.code)
                .find("td")
                .last()
                .should("contain", "Not detected")
                .and(($cell) => {
                  if (unit) expect($cell[0].innerText, "no unit").not.to.contain(unit[1]);
                });
              step("A second entry of the same test is not offered and is refused");
              cy.contains("tr", first.code).find("input[name=value]").should("not.exist");
              cy.request(page).then(({ body }) => {
                const token = new DOMParser().parseFromString(body, "text/html").querySelector("input[name=csrf_token]").value;
                // The page the refusal redirects to shows its message once.
                cy.request({
                  method: "POST",
                  url: `${page}/results`,
                  form: true,
                  body: { csrf_token: token, sample_test_id: first.id, value: "0.009" },
                })
                  .its("body")
                  .then((shown) => new DOMParser().parseFromString(shown, "text/html").querySelector(".alert-danger")?.textContent || "")
                  .should("contain", `The result of ${first.code} · Lead (Pb) is already entered.`);
              });
              reportedResult(first).its("value").should("eq", 0.008);
              step("The first row shows 0.008");
              cy.contains("tr", first.code).find("td").last().should("contain", "0.008");
            });
          }),
        ),
      ),
    );
  });
});
