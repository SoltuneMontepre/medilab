import { openTab, pick, saveAndWait } from "../../../support/form";
import { step } from "../../../support/steps";
import { callAs, callRefused, refAs } from "../../../support/odoo";
import { openBooking } from "../wf-03-testing-scheduling/setup";
import { ACTIONS, ADMINISTRATOR, PARAMETERS, REASON, TESTER, assignedTest, clearDrafts, outsourcedTest, suggestedTest } from "./setup";

const LAB_HEAD = "demo.lab_head";
const HEAD = "demo.head_of_chemistry";
const MICROBIOLOGY_HEAD = "demo.head_of_microbiology";
const OUTSOURCE = "button[name=action_open_outsource]";
const REQUEST_TESTS = ".o_field_widget[name=test_ids] .o_data_row";
const DISPATCH = "medilab.subcontract.dispatch";
const DISPATCH_TESTS = ".o_field_widget[name=sample_test_ids] .o_data_row";

// The sample and the test request of a sample test.
function recordsOf(test) {
  return callAs(ADMINISTRATOR, "medilab.sample.test", "read", [[test.id], ["sample_id"]]).then(([{ sample_id: [sampleId] }]) =>
    callAs(ADMINISTRATOR, "medilab.sample", "read", [[sampleId], ["request_id"]]).then(([{ request_id: [requestId] }]) => ({
      sample: { model: "medilab.sample", id: sampleId },
      request: { model: "medilab.test.request", id: requestId },
    })),
  );
}

// The row of the test on the Tests tab of its test request.
function requestRow(request, test) {
  cy.openRecord(request);
  openTab("tests");
  return cy.contains(REQUEST_TESTS, test.code);
}

// The row of the test on the Tests tab of its sample, which holds only that test.
function sampleRow(sample) {
  cy.openRecord(sample);
  openTab("tests");
  return cy.get(REQUEST_TESTS).should("have.length", 1);
}

// The outsource dialog of a sample test as a login fills it with a reason, through cadmium's subcontracted way.
function outsourceDialogAs(login, test) {
  return refAs(login, PARAMETERS[test.kind].way).then((way) =>
    callAs(login, "medilab.sample.test.outsource", "create", [{ sample_test_id: test.id, parameter_method_id: way.id, reason: REASON }]),
  );
}

// The tester starts the test's booking, which the plan reserved for them or the head approves first.
function startedBooking(test) {
  return openBooking(test).then((booking) => {
    if (booking.status === "proposed") callAs(HEAD, "medilab.sample.test", "action_approve_booking", [[test.id]]);
    return openBooking(test).then((scheduled) => {
      expect(scheduled, "booking given a slot").to.include({ status: "scheduled" });
      callAs(TESTER, "medilab.machine.booking", "action_start", [[scheduled.id]]);
      return cy.wrap(scheduled, { log: false });
    });
  });
}

describe("WF-05 Sending a test to a subcontractor", () => {
  it("MTC-WF05-038 lets the lab head outsource straight away, with a reason, a test of a department they do not belong to from its test request", () => {
    clearDrafts();
    assignedTest("cadmium", { days: 30 }).then((test) =>
      recordsOf(test).then(({ request }) => {
        callAs(LAB_HEAD, "medilab.sample.test", "read", [[test.id], ["outsourcing_suggested", "can_outsource"]]).should(([read]) => {
          expect(read.outsourcing_suggested, "no outsourcing suggestion").to.equal(false);
          expect(read.can_outsource, "the lab head may outsource it").to.equal(true);
        });

        step("The head of Microbiology, which does not test cadmium, cannot outsource it straight away");
        callAs(MICROBIOLOGY_HEAD, "medilab.sample.test", "read", [[test.id], ["can_outsource"]]).its("0.can_outsource").should("eq", false);
        cy.signInAs("head_of_microbiology");
        outsourceDialogAs(MICROBIOLOGY_HEAD, test).then((wizard) =>
          callRefused("medilab.sample.test.outsource", "action_outsource", [[wizard]]).should(
            "match",
            /^Only the department testing .+ can outsource it straight away\.$/,
          ),
        );
        cy.readRecord(test, ["status"]).its("status").should("eq", "assigned");

        step("The lab head outsources it from the test's row on its test request, with a reason");
        cy.signInAs("lab_head");
        requestRow(request, test).find(OUTSOURCE).should("be.visible").click();
        cy.get(".modal:visible").within(() => {
          cy.get("button[name=action_outsource]").click();
          cy.get("[name=reason].o_field_invalid").should("be.visible");
          cy.get("[name=reason] textarea").type(REASON);
          cy.get("button[name=action_outsource]").click();
        });

        step("The test waits outsourced, with the reason, in a draft dispatch");
        // Outsourcing writes the dispatch's documents, which can take a while before its form opens.
        cy.location("pathname", { timeout: 90000 }).should("match", /medilab\.subcontract\.dispatch\/\d+$/);
        cy.contains(DISPATCH_TESTS, test.code).should("be.visible");
        cy.readRecord(test, ["status", "emergency_outsource_reason", "dispatch_ids"]).should((read) => {
          expect(read.status).to.equal("outsourced");
          expect(read.emergency_outsource_reason).to.equal(REASON);
          expect(read.dispatch_ids).to.have.length(1);
        });
      }),
    );
  });

  it("MTC-WF05-039 offers Outsource on the test's rows of its test request and sample only until the test has a result", () => {
    assignedTest("cadmium", { days: 30 }).then((test) =>
      recordsOf(test).then(({ request, sample }) => {
        // Only people who read test requests, such as the lab head, open the test request; a head of department works
        // from the sample.
        step("The lab head sees Outsource on the test's row of its test request");
        cy.signInAs("lab_head");
        requestRow(request, test).find(OUTSOURCE).should("be.visible");
        step("The head of department sees it on the test's row of its sample");
        cy.signInAs("head_of_chemistry");
        sampleRow(sample).find(OUTSOURCE).should("be.visible");

        step("The tester enters a result");
        callAs(TESTER, "medilab.test.result", "create", [{ sample_test_id: test.id, value: 2.5 }]);
        for (const login of [LAB_HEAD, HEAD]) {
          callAs(login, "medilab.sample.test", "read", [[test.id], ["status", "can_outsource"]]).should(([read]) => {
            expect(read.status).to.equal("testing");
            expect(read.can_outsource, login).to.equal(false);
          });
        }

        step("The test request's row no longer offers Outsource to the lab head");
        cy.signInAs("lab_head");
        requestRow(request, test).find(OUTSOURCE).should("not.exist");

        step("Neither the sample's row nor the test offers it to the head of department, and outsourcing it is refused");
        cy.signInAs("head_of_chemistry");
        sampleRow(sample).find(OUTSOURCE).should("not.exist");
        cy.openRecord(test);
        cy.contains(`${ACTIONS} button`, "Outsource").should("not.exist");
        outsourceDialogAs(HEAD, test).then((wizard) =>
          callRefused("medilab.sample.test.outsource", "action_outsource", [[wizard]]).should(
            "match",
            /^.+ already has a result, so it cannot be outsourced\.$/,
          ),
        );
        cy.readRecord(test, ["status", "dispatch_ids"]).should((read) => {
          expect(read.status).to.equal("testing");
          expect(read.dispatch_ids).to.be.empty;
        });
      }),
    );
  });

  it("MTC-WF05-043 lets the head outsource a started test without a result, which ends its measurement and testing task", () => {
    clearDrafts();
    assignedTest("cadmium", { days: 30 }).then((test) =>
      startedBooking(test).then((booking) => {
        callAs(HEAD, "medilab.sample.test", "read", [[test.id], ["status", "result_ids", "can_outsource"]]).should(([read]) => {
          expect(read.status).to.equal("testing");
          expect(read.result_ids).to.be.empty;
          expect(read.can_outsource, "the head may outsource it").to.equal(true);
        });

        step("The head of department outsources the started test straight away, with a reason");
        cy.signInAs("head_of_chemistry");
        cy.openRecord(test);
        cy.contains(`${ACTIONS} button:visible`, "Outsource").click();
        cy.get(".modal:visible").within(() => {
          cy.get("[name=reason] textarea").type(REASON);
          cy.get("button[name=action_outsource]").click();
        });
        // Outsourcing writes the dispatch's documents, which can take a while before its form opens.
        cy.location("pathname", { timeout: 90000 }).should("match", /medilab\.subcontract\.dispatch\/\d+$/);
        cy.contains(DISPATCH_TESTS, test.code).should("be.visible");

        step("Its measurement ends without a result, and its testing task is cancelled");
        cy.readRecord(test, ["status", "result_ids", "emergency_outsource_reason"]).should((read) => {
          expect(read.status).to.equal("outsourced");
          expect(read.result_ids).to.be.empty;
          expect(read.emergency_outsource_reason).to.equal(REASON);
        });
        callAs(ADMINISTRATOR, "medilab.machine.booking", "read", [[booking.id], ["status", "finished_at"]]).should(([read]) => {
          expect(read.status).to.equal("done");
          expect(read.finished_at, "finished").to.be.a("string");
        });
        callAs(ADMINISTRATOR, "medilab.task", "search_read", [
          [
            ["document_model", "=", "medilab.sample.test"],
            ["document_id", "=", test.id],
          ],
        ], { fields: ["status"] }).should((tasks) => {
          expect(tasks.map((task) => task.status)).to.deep.equal(["cancelled"]);
        });
      }),
    );
  });

  it("MTC-WF05-040 shows the lab head Outsource among the ways out of a test on any department's planning board", () => {
    clearDrafts();
    suggestedTest("cadmium").then((test) =>
      refAs(LAB_HEAD, "sol_demo.demo_hr_department_chemistry").then((chemistry) => {
        step("The lab head opens the Chemistry planning board and the card of the test");
        cy.signInAs("lab_head");
        cy.intercept("POST", "/web/dataset/call_kw/medilab.planning.board/get_planning_data").as("plan");
        cy.visit("/odoo/planning-board");
        cy.wait("@plan");
        // The lab head's board opens on the first department with testers; Chemistry may be it.
        cy.get("select.o_plan_select").then(($select) => {
          if ($select.val() === String(chemistry.id)) return;
          cy.wrap($select).select(String(chemistry.id));
          cy.wait("@plan");
        });
        cy.get("@plan").its("response.body.result").then(({ department, queue }) => {
          expect(department.id, "the Chemistry board").to.equal(chemistry.id);
          const row = queue.find((item) => item.id === test.id);
          expect(row, "the test on the board").to.exist;
          expect(row.ways_out, "its ways out").to.include("outsource");
        });
        cy.get(".o_plan_search input").type(test.code);
        cy.contains(".o_plan_item", test.code).click();

        step("Outsource opens the outsource dialog, which puts the test in a draft dispatch");
        cy.contains(".o_plan_drawer .o_plan_way", /^(Outsource|Gửi thầu phụ)$/).click();
        cy.get(".modal:visible").within(() => {
          cy.get("[name=reason]").should("not.exist");
          cy.get("button[name=action_outsource]").click();
        });
        // Outsourcing writes the dispatch's documents, which can take a while before its form opens.
        cy.location("pathname", { timeout: 90000 }).should("match", /medilab\.subcontract\.dispatch\/\d+$/);
        cy.contains(DISPATCH_TESTS, test.code).should("be.visible");
        cy.readRecord(test, ["status"]).its("status").should("eq", "outsourced");
      }),
    );
  });

  it("MTC-WF05-041 shows Send on a draft dispatch only once it can be sent, and says why not before", () => {
    outsourcedTest().then(({ dispatch }) => {
      step("The draft dispatch without a carrier does not show Send and says what it needs");
      cy.signInAs("head_of_chemistry");
      cy.openRecord(dispatch);
      cy.get(`${ACTIONS} button[name=action_send]`).should("not.exist");
      cy.get(".o_form_view .alert [name=send_refusal]").should(
        "contain",
        `Enter the sample delivery staff or the delivery service taking ${dispatch.code}.`,
      );

      step("Once its carrier is chosen and saved, Send shows and sends it");
      cy.intercept("POST", `/web/dataset/call_kw/${DISPATCH}/lock_take`).as("lockTaken");
      pick("courier_id", "Võ Văn Tài");
      cy.wait("@lockTaken");
      saveAndWait(DISPATCH);
      cy.get(".o_form_view .alert [name=send_refusal]").should("not.exist");
      // The status is read once, so it is read only after the server has answered Send.
      cy.intercept("POST", `/web/dataset/call_button/${DISPATCH}/action_send`).as("sent");
      cy.sendRecord();
      cy.wait("@sent");
      cy.readRecord(dispatch, ["status"]).its("status").should("eq", "sent");
    });
  });

  it("MTC-WF05-042 never shows Outsource to a tester on the test or its sample, and never opens its test request", () => {
    assignedTest("cadmium", { days: 30 }).then((test) =>
      recordsOf(test).then(({ request, sample }) => {
        callAs(HEAD, "medilab.sample.test", "read", [[test.id], ["can_outsource"]]).its("0.can_outsource").should("eq", true);

        step("The tester assigned to the test sees no Outsource on it or on its sample's tests");
        cy.signInAs("tester");
        cy.openRecord(test);
        cy.contains(`${ACTIONS} button`, "Outsource").should("not.exist");
        sampleRow(sample).find(OUTSOURCE).should("not.exist");
        callAs(TESTER, "medilab.sample.test", "read", [[test.id], ["can_outsource"]]).its("0.can_outsource").should("eq", false);

        step("A tester does not read its test request");
        callRefused("medilab.test.request", "read", [[request.id], ["test_ids"]]).should(
          "match",
          /^You are not allowed to access 'Test Request' \(medilab\.test\.request\) records\./,
        );
      }),
    );
  });
});
