import { save, search } from "../../../support/form";
import { becomeVisitor, callAs, callRefused, refAs, taskLabel } from "../../../support/odoo";
import { step } from "../../../support/steps";
import {
  ADMINISTRATOR,
  CHANGE_CHAIN,
  LAB_HEAD,
  LEAD_VALUE,
  TESTER,
  addFinalLevel,
  approvalTasks,
  approvedResult,
  changeRequestsToSign,
  codeOf,
  issuedReport,
  removeFinalLevel,
  requestedChange,
  signatures,
  signedResult,
  verificationPath,
} from "./setup";

const BUTTONS = ".o_form_view .o_statusbar_buttons";
const WITHDRAW = `${BUTTONS} button[name=action_withdraw]`;
const CHANGE = "Change the lead result from 0.008 to 0.006 mg/L.";
const REASON = "The value was copied from the wrong line of the AAS log.";
// What a change request leaves unchanged on its result until it is applied.
const RESULT_FIELDS = ["status", "version", "value", "is_replaced", "write_date"];
const LAB_HEAD_PERSON = "sol_demo.demo_person_lab_head";
const LAB_HEAD_ROLE = "sol_demo.demo_role_lab_head";
const HEAD_ROLE = "sol_demo.demo_role_head_of_department";
// The warning of a report's verification page while an approved change request corrects it.
const CORRECTION = '[data-verification="correction"]';
// The operations board's links to the person's work, by their text.
const WORK_LINKS = ".o_ops_cc_link span, .o_ops_work_link span";

// Raises a change request from the open document's Request a Change dialog, filled with `change` and `reason`.
function raiseChange(change, reason) {
  cy.contains(`${BUTTONS} button`, "Request a Change").should("be.visible").click();
  cy.get(".modal:visible").within(() => {
    if (change) cy.get(".o_field_widget[name=requested_change] textarea").type(change);
    if (reason) cy.get(".o_field_widget[name=reason] textarea").type(reason);
    cy.get("button[name=action_raise]").click();
  });
}

// Closes the refusal of the Request a Change dialog, then the dialog.
function discardRefusedChange() {
  cy.get(".o_error_dialog .btn-close").click();
  cy.get(".o_error_dialog").should("not.exist");
  cy.get(".modal:visible .modal-footer button.btn-secondary").click();
  cy.get(".modal").should("not.exist");
}

// Withdraws the signed-in signer's signature from the open result, confirming what it reopens.
function withdraw() {
  cy.get(WITHDRAW).click();
  cy.get(".modal:visible button[name=action_confirm]").click();
  cy.get(".modal").should("not.exist");
  cy.get(WITHDRAW).should("not.exist");
}

// Raises the change request on the open document and yields it, opened as Odoo opens it after raising.
function raiseRequest(change, reason) {
  raiseChange(change, reason);
  cy.get(".modal").should("not.exist");
  cy.location("pathname").should("match", /\/medilab\.change\.request\/\d+$/);
  cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Requested");
  return cy.location("pathname").then((path) => ({ model: "medilab.change.request", id: Number(path.split("/").pop()) }));
}

// The lab head approves the open change request, the chain's only level, and confirms it.
function approveRequest() {
  cy.signRecord("action_request_sign", { confirm: true });
  cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Applied");
}

// The change requests raised on a document.
function changeRequests(document) {
  return callAs(
    ADMINISTRATOR,
    "medilab.change.request",
    "search_read",
    [
      [
        ["document_model", "=", document.model],
        ["document_id", "=", document.id],
      ],
    ],
    { fields: ["status"] },
  );
}

// The fields of a document as the signed-in user reads them, with its signatures.
function withSignatures(document, fields) {
  return cy.readRecord(document, fields).then((record) => signatures(document).then((rows) => ({ record, signatures: rows })));
}

// A task neither done nor cancelled.
const isOpen = (task) => !["done", "cancelled"].includes(task.status);

// The approval tasks of a change request that are still open.
function openApprovalTasks(request) {
  return approvalTasks(request).then((tasks) => tasks.filter(isOpen));
}

// Odoo's UTC date and time, such as 2026-12-23 08:00:00, in milliseconds.
const utc = (value) => Date.parse(`${value.replace(" ", "T")}Z`);

// The operations board of the demo user of `role`, once it has read the laboratory.
function openBoard(role) {
  cy.signInAs(role);
  cy.visit("/odoo/tasks");
  // The board reads the whole laboratory at once, which takes longer than a form.
  return cy.get(".o_ops_board .o_ops_kpi_strip, .o_ops_board .o_ops_body_personal", { timeout: 30000 });
}

// The board's link to the `count` change requests waiting for the signed-in person's approval.
function changeRequestLink(count) {
  const label = count === 1 ? "1 change request to approve" : `${count} change requests to approve`;
  return cy.contains(WORK_LINKS, new RegExp(`^${label}$`));
}

describe("SF-03 Change request on a signed document", () => {
  // A3, E2 and the moving approval task add a level to the chain of results or of their change requests, which every
  // other document is signed without; it is removed even when a test fails.
  beforeEach(() => {
    removeFinalLevel();
    removeFinalLevel(CHANGE_CHAIN);
  });
  afterEach(() => {
    removeFinalLevel();
    removeFinalLevel(CHANGE_CHAIN);
  });

  it("TC-SF03-M replaces a completed result by a new version once the chain signs the tester's change request", () => {
    approvedResult().then((result) => {
      cy.signInAs("tester");
      cy.openRecord(result);
      cy.get(WITHDRAW).should("not.exist");
      raiseRequest(CHANGE, REASON).then((request) => {
        cy.get(".o_field_widget[name=requested_change]").should("contain", CHANGE);
        cy.get(".o_field_widget[name=reason]").should("contain", REASON);
        // The result takes no second change request while this one is open.
        cy.openRecord(result);
        cy.contains(`${BUTTONS} button`, "Request a Change").should("not.exist");

        cy.signInAs("lab_head");
        cy.openRecord(request);
        approveRequest();
        // The correction goes to the tester who held the test, whom the request names as its corrector.
        cy.get(".o_field_widget[name=corrector_id]").should("not.be.empty");
        cy.readRecord(request, ["corrector_id"]).then(({ corrector_id: corrector }) => {
          callAs(ADMINISTRATOR, "medilab.test.result", "read", [[result.id], ["sample_test_id"]])
            .then(([read]) =>
              callAs(
                ADMINISTRATOR,
                "medilab.task",
                "search_read",
                [
                  [
                    ["document_model", "=", "medilab.sample.test"],
                    ["document_id", "=", read.sample_test_id[0]],
                    ["status", "=", "assigned"],
                  ],
                ],
                { fields: ["assignee_id"] },
              ),
            )
            .should((tasks) => {
              expect(corrector, "corrector").to.be.an("array");
              expect(tasks.map((task) => task.assignee_id[0])).to.deep.equal([corrector[0]]);
            });
        });
        cy.readRecord(request, ["status", "new_document_id"]).then(({ status, new_document_id: version }) => {
          expect(status).to.equal("applied");
          cy.contains(`${BUTTONS} button`, "Open New Version").click();
          cy.location("pathname").should("contain", `/medilab.test.result/${version}`);
          cy.get(".o_field_widget[name=version]").should("have.text", "2");
          cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Draft");
          cy.readRecord({ model: "medilab.test.result", id: version }, ["replaces_id", "status", "is_reported"]).should((read) => {
            expect(read.replaces_id[0], "replaces").to.equal(result.id);
            expect(read.status).to.equal("none");
            expect(read.is_reported, "reported in place of the old version").to.be.true;
          });
        });

        // The replaced version keeps its signed value and stays readable.
        cy.signInAs("tester");
        cy.openRecord(result);
        cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Approved");
        cy.contains(".o_test_result_chip", "Replaced").should("be.visible");
        cy.contains(`${BUTTONS} button`, "Request a Change").should("not.exist");
        cy.readRecord(result, ["status", "version", "value", "is_replaced"]).should((read) => {
          expect(read).to.deep.equal({ id: result.id, status: "approved", version: 1, value: LEAD_VALUE, is_replaced: true });
        });
      });
    });
  });

  it("TC-SF03-M partial puts a raised change request in the Lab Head's to-do list as a task that opens it to approve, which approving closes", () => {
    const ids = {};
    refAs(ADMINISTRATOR, LAB_HEAD_PERSON).then(({ id }) => (ids.labHead = id));
    approvedResult().then((result) =>
      requestedChange(result, CHANGE, REASON).then((request) =>
        codeOf(request).then((code) => {
          step("Raising the change request gives the Lab Head, the only holder of its level's role, a task due in 24 hours");
          approvalTasks(request).then((tasks) => {
            expect(tasks, "approval tasks").to.have.length(1);
            const [task] = tasks;
            expect(task.name).to.equal(`Change request approval: ${code}`);
            expect(task.status).to.equal("assigned");
            expect(task.assignee_id[0], "the Lab Head").to.equal(ids.labHead);
            expect(task.test_request_id[0], "the test request of the result").to.equal(result.request);
            expect((utc(task.deadline) - utc(task.create_date)) / 3600000, "hours to the deadline").to.be.closeTo(24, 0.1);

            step("The Lab Head opens the task from their to-do list, which opens the change request to approve");
            cy.signInAs("lab_head");
            cy.visit("/odoo/my-tasks");
            search(code);
            cy.contains(".o_data_row", taskLabel(task)).find("td[name=name]").click();
            cy.location("pathname").should("contain", `/medilab.change.request/${request.id}`);
            cy.get(".o_field_widget[name=code]").should("contain", code);
            cy.get(`${BUTTONS} button[name=action_request_sign]`).should("be.visible");

            step("Approving the change request closes the task");
            approveRequest();
            approvalTasks(request).should((after) => expect(after.map((each) => each.status)).to.deep.equal(["done"]));
          });
        }),
      ),
    );
  });

  it("TC-SF03-M partial moves the open approval task to the next level's role after a signature, and back when it is withdrawn", () => {
    const ids = {};
    refAs(ADMINISTRATOR, LAB_HEAD_PERSON).then(({ id }) => (ids.labHead = id));
    refAs(ADMINISTRATOR, LAB_HEAD_ROLE).then(({ id }) => (ids.labHeadRole = id));
    refAs(ADMINISTRATOR, HEAD_ROLE).then(({ id }) => (ids.headRole = id));
    // The change requests of results are signed by the lab head, then by the heads of department.
    addFinalLevel(HEAD_ROLE, CHANGE_CHAIN);
    const withLabHead = (tasks) => {
      expect(tasks, "open approval tasks").to.have.length(1);
      expect(tasks[0].role_id[0], "the Lab Head's role").to.equal(ids.labHeadRole);
      expect(tasks[0].assignee_id[0], "the Lab Head").to.equal(ids.labHead);
    };
    approvedResult().then((result) =>
      requestedChange(result, CHANGE, REASON).then((request) => {
        step("The task of the raised change request waits for the Lab Head, who signs the first level");
        openApprovalTasks(request).should(withLabHead);

        step("Once the Lab Head signs, the task waits in the queue of the heads of department, who sign the next level");
        callAs(LAB_HEAD, request.model, "action_sign", [[request.id]]);
        openApprovalTasks(request).should((tasks) => {
          expect(tasks, "open approval tasks").to.have.length(1);
          expect(tasks[0].role_id[0], "the heads of department's role").to.equal(ids.headRole);
          expect(tasks[0].assignee_id, "assignee of a role several people hold").to.equal(false);
          expect(tasks[0].status).to.equal("open");
        });

        step("The Lab Head withdraws their signature, and the task waits for them again");
        callAs(LAB_HEAD, request.model, "action_withdraw", [[request.id]]);
        openApprovalTasks(request).should(withLabHead);

        step("Rejecting the change request closes the task");
        callAs(LAB_HEAD, request.model, "action_reject", [[request.id], "The AAS log shows 0.008 mg/L, so the measured value stands."]);
        approvalTasks(request).should((tasks) => {
          expect(tasks.filter(isOpen), "open approval tasks").to.be.empty;
          expect(tasks.at(-1).status, "the last task").to.equal("done");
        });
      }),
    );
  });

  it("TC-SF03-M partial links the Lab Head's operations board to the change requests waiting for their approval", () => {
    approvedResult().then((result) =>
      requestedChange(result, CHANGE, REASON).then((request) =>
        codeOf(request).then((code) => {
          step("The Lab Head's board links to the change requests waiting for their approval, the raised one among them");
          changeRequestsToSign(LAB_HEAD).then((waiting) => {
            expect(waiting, "waiting for the Lab Head").to.include(request.id);
            openBoard("lab_head");
            changeRequestLink(waiting.length).click();
            cy.get(".o_list_renderer .o_data_row").should("have.length", waiting.length);
            cy.contains(".o_data_row", code).should("be.visible");
          });

          step("Once the Lab Head approves it, the board no longer counts it");
          callAs(LAB_HEAD, request.model, "action_sign", [[request.id]]);
          changeRequestsToSign(LAB_HEAD).then((waiting) => {
            expect(waiting, "waiting for the Lab Head").not.to.include(request.id);
            openBoard("lab_head");
            if (waiting.length) {
              changeRequestLink(waiting.length).should("be.visible");
            } else {
              cy.contains(WORK_LINKS, /change requests? to approve/).should("not.exist");
            }
          });
        }),
      ),
    );
  });

  it("TC-SF03-A1 creates a new version of an issued report once the lab head approves its change request, and its verification page warns of the correction", () => {
    issuedReport().then((report) => {
      verificationPath(report).as("verification");
      cy.signInAs("sample_delivery_staff");
      cy.openRecord(report);
      raiseRequest("Reissue the report with the customer's new registered name.", "The customer changed its business registration.").then(
        (request) => {
          // The report takes no second change request while this one is open.
          cy.openRecord(report);
          cy.contains(`${BUTTONS} button`, "Request a Change").should("not.exist");
          // A change request not approved yet gives the report's verification page no warning.
          becomeVisitor();
          cy.get("@verification").then((path) => cy.visit(path));
          cy.contains("td", report.code);
          cy.get(CORRECTION).should("not.exist");

          cy.signInAs("lab_head");
          cy.openRecord(request);
          approveRequest();
          cy.readRecord(request, ["new_document_id"]).then(({ new_document_id: version }) => {
            cy.contains(`${BUTTONS} button`, "Open New Version").click();
            cy.location("pathname").should("contain", `/medilab.test.report/${version}`);
            cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Draft");
            cy.readRecord({ model: "medilab.test.report", id: version }, ["replaces_id", "version", "status", "code"]).should((read) => {
              expect(read.replaces_id[0], "replaces").to.equal(report.id);
              expect(read.version).to.equal(2);
              expect(read.status).to.equal("draft");
              expect(read.code, "numbered when issued").to.be.false;
            });
          });
          // The issued version keeps its number and its PDF.
          cy.readRecord(report, ["code", "version", "attachment_id"]).should((read) => {
            expect(read.code).to.equal(report.code);
            expect(read.version).to.equal(1);
            expect(read.attachment_id, "PDF").to.be.an("array");
          });
          // Until the replacement is issued, the verification page shows the sent report and its PDF, and warns that the
          // approved change request is correcting it.
          codeOf(request).then((code) => {
            becomeVisitor();
            cy.get("@verification").then((path) => {
              cy.visit(path);
              cy.contains("td", report.code);
              cy.contains("a", "View PDF").should("have.attr", "href", `${path}/pdf`);
            });
            cy.get(CORRECTION).should("be.visible").and("contain", code);
          });
        },
      );
    });
  });

  it("TC-SF03-A2 keeps the signed result unchanged and the reason when the chain rejects the change request", () => {
    const reason = "The AAS log shows 0.008 mg/L on the line of this sample, so the measured value stands.";
    approvedResult().then((result) => {
      callAs(TESTER, "medilab.test.result", "read", [[result.id], RESULT_FIELDS]).then(([before]) => {
        requestedChange(result, CHANGE, REASON).then((request) => {
          cy.signInAs("lab_head");
          cy.openRecord(request);
          cy.rejectRecord(reason);
          cy.get(".o_field_widget[name=status] .o_arrow_button_current").should("contain", "Rejected");
          cy.get(".o_field_widget[name=rejection_reason]").should("contain", reason);
          cy.get(`${BUTTONS} button[name=action_request_sign]`).should("not.exist");
          cy.readRecord(request, ["status", "rejection_reason", "new_document_id"]).should((read) => {
            expect(read.status).to.equal("rejected");
            expect(read.rejection_reason).to.equal(reason);
            expect(read.new_document_id, "new version").to.equal(0);
          });
          // The rejection closes the Lab Head's approval task.
          approvalTasks(request).should((tasks) => expect(tasks.map((task) => task.status)).to.deep.equal(["done"]));
          callAs(TESTER, "medilab.test.result", "read", [[result.id], RESULT_FIELDS])
            .its("0")
            .should("deep.equal", before);
          callAs(TESTER, "medilab.test.result", "search", [[["replaces_id", "=", result.id]]]).should("be.empty");
        });
      });
    });
  });

  it("TC-SF03-A3 lets signers withdraw from the top level down before the process is completed, which reopens the document", () => {
    addFinalLevel();
    signedResult().then((result) => {
      cy.signInAs("head_of_chemistry");
      cy.openRecord(result);
      withdraw();
      cy.readRecord(result, ["status"]).its("status").should("eq", "requested");

      cy.signInAs("tester");
      cy.openRecord(result);
      withdraw();
      cy.readRecord(result, ["status", "document_version"]).should("deep.equal", {
        id: result.id,
        status: "none",
        document_version: 2,
      });
      signatures(result).should((rows) => {
        expect(rows.map((row) => row.level_name)).to.deep.equal(["Tester", "Head of department"]);
        rows.forEach((row) => expect(row.withdrawn_at, `${row.level_name} withdrawn`).to.be.a("string"));
      });

      // What the signers approved can be edited again.
      cy.get(".o_field_widget[name=value] input").clear().type("0.006");
      save();
      cy.readRecord(result, ["value"]).its("value").should("eq", 0.006);
    });
  });

  it("TC-SF03-E1 refuses a change request without what to change or why", () => {
    approvedResult().then((result) => {
      const read = () =>
        changeRequests(result).then((requests) =>
          callAs(TESTER, "medilab.test.result", "read", [[result.id], RESULT_FIELDS]).then(([read]) => ({ requests, result: read })),
        );
      cy.signInAs("tester");
      cy.openRecord(result);
      cy.expectRefusal({
        read,
        action: () => raiseChange(CHANGE, ""),
        message: "Say what to change and why.",
      });
      discardRefusedChange();

      cy.expectRefusal({
        read,
        action: () => raiseChange(" ", REASON),
        message: "Say what to change and why.",
      });
      read().its("requests").should("be.empty");
    });
  });

  it("TC-SF03-E2 refuses withdrawing a signature while a later one stands, or once the process is completed", () => {
    addFinalLevel();
    signedResult().then((result) => {
      cy.signInAs("tester");
      cy.openRecord(result);
      cy.get(WITHDRAW).should("not.exist");
      const read = () => withSignatures(result, ["status", "document_version", "write_date"]);
      read().then((before) => {
        callRefused("medilab.test.result", "action_withdraw", [[result.id]]).should("eq", "Withdraw the signatures given after yours first.");
        read().should("deep.equal", before);
      });
    });

    removeFinalLevel();
    approvedResult().then((result) => {
      cy.signInAs("head_of_chemistry");
      cy.openRecord(result);
      cy.get(WITHDRAW).should("not.exist");
      const read = () => withSignatures(result, RESULT_FIELDS);
      read().then((before) => {
        expect(before.record.status).to.equal("approved");
        callRefused("medilab.test.result", "action_withdraw", [[result.id]]).should(
          "eq",
          "The process of the document is completed, so a signature cannot be withdrawn.",
        );
        read().should("deep.equal", before);
      });
    });
  });
});
