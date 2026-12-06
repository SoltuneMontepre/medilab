import { callAs, callRefused } from "../../../support/odoo";
import { step } from "../../../support/steps";
import { ADMIN, TESTER, release, schedulingFixture, typeTime } from "../../features/laboratory/scheduling/setup";

const FIELDS = ["status", "starts_at", "machine_id", "requested_start", "move_reason", "move_refusal_reason", "is_pinned"];
const REASON = "Internal proficiency test that morning.";
const REFUSAL = "The machine is calibrated then.";

const readBooking = (id) => callAs(ADMIN, "medilab.machine.booking", "read", [[id], FIELDS]).then(([row]) => row);

// The tester asks for the move over RPC, as Book Machine does.
function askAs(login, booking, start) {
  return callAs(login, "medilab.machine.booking.book", "create", [
    { booking_id: booking.id, machine_id: booking.machine_id[0], starts_at: start, move_reason: REASON },
  ]).then((dialog) => callAs(login, "medilab.machine.booking.book", "action_confirm", [[dialog]]));
}

// Gives a login the language for the test and yields the one it had.
function withLanguage(login, lang) {
  return callAs(ADMIN, "res.users", "search_read", [[["login", "=", login]], ["lang"]]).then(([user]) =>
    callAs(ADMIN, "res.users", "write", [[user.id], { lang }]).then(() => ({ id: user.id, lang: user.lang })),
  );
}

describe("US-T34 and US-LH14 reschedule requests", () => {
  let fixture;
  let languages;
  beforeEach(() => {
    fixture = undefined;
    languages = [];
    return schedulingFixture(2, (created) => (fixture = created));
  });
  afterEach(() => {
    languages.forEach(({ id, lang }) => callAs(ADMIN, "res.users", "write", [[id], { lang }]));
    return release(fixture);
  });

  it("US-T34 lets a tester ask to move a reserved booking, which keeps its slot until the Lab Head approves", () => {
    const [id] = fixture.bookings;
    const slot = fixture.slots[2];
    readBooking(id).then((before) => {
      step("The tester cannot move the reserved booking on its form");
      cy.signInAs("tester");
      cy.visit(`/odoo/machine-schedule/${id}`);
      cy.get('.o_field_widget[name="starts_at"]').should("have.class", "o_readonly_modifier");
      callRefused("medilab.machine.booking", "write", [[id], { starts_at: slot }]).should("contain", "Ask the Lab Head");

      step("The tester asks to move it with Book Machine and a reason");
      cy.get(".o_form_statusbar button[name=action_book]").click();
      cy.get(".modal .o_field_widget[name=move_reason]").should("have.class", "o_required_modifier");
      cy.contains(".modal .o_form_label", "Reason to Move").should("be.visible");
      cy.contains(".modal-footer button", "Book").should("not.exist");
      typeTime(slot, fixture.displayZone, "starts_at", ".modal");
      cy.get(".modal .o_field_widget[name=move_reason] textarea").type(REASON);
      cy.contains(".modal-footer button", "Ask to Move").click();
      cy.get(".modal").should("not.exist");
      readBooking(id).should((row) => {
        expect([row.status, row.starts_at, row.machine_id]).to.deep.equal(["scheduled", before.starts_at, before.machine_id]);
        expect([row.requested_start, row.move_reason]).to.deep.equal([slot, REASON]);
      });
      cy.get(".o_field_widget[name=move_reason]").should("contain", REASON);
      cy.get("button[name=action_take_back_move]").should("be.visible");
      cy.get("button[name=action_approve_move]").should("not.exist");
      cy.screenshot("tester-asked-to-move");

      step("The head of the department sees the request but does not decide it");
      cy.signInAs("head_of_department");
      cy.visit(`/odoo/machine-schedule/${id}`);
      cy.get(".o_field_widget[name=move_reason]").should("contain", REASON);
      cy.get("button[name=action_approve_move]").should("not.exist");
      cy.get("button[name=action_refuse_move]").should("not.exist");
      callRefused("medilab.machine.booking", "action_approve_move", [[id]]).should("contain", "Only the Lab Head");
      cy.screenshot("head-of-department-sees-request");

      step("The Lab Head approves the move, which moves and pins the booking");
      cy.signInAs("lab_head");
      cy.visit(`/odoo/machine-schedule/${id}`);
      cy.get("button[name=action_refuse_move]").should("have.class", "btn-danger");
      cy.screenshot("lab-head-decides-move");
      cy.get("button[name=action_approve_move]").should("have.class", "btn-success").click();
      cy.get("button[name=action_approve_move]").should("not.exist");
      readBooking(id).should((row) => {
        expect([row.status, row.starts_at, row.is_pinned]).to.deep.equal(["scheduled", slot, true]);
        expect([row.requested_start, row.move_reason]).to.deep.equal([false, false]);
      });
    });
  });

  it("US-LH14 lets the Lab Head refuse a move only with a reason, and the tester take back another", () => {
    const [refused, takenBack] = fixture.bookings;
    callAs(ADMIN, "medilab.machine.booking", "read", [fixture.bookings, ["machine_id", "starts_at"]]).then((rows) => {
      rows.forEach((row, index) => askAs(TESTER, row, fixture.slots[2 + index]));

      step("The Lab Head refuses one move and must give the reason");
      cy.signInAs("lab_head");
      cy.visit(`/odoo/machine-schedule/${refused}`);
      cy.get("button[name=action_refuse_move]").click();
      cy.contains(".modal-footer button", "Refuse Move").should("have.class", "btn-danger").click();
      cy.get(".modal .o_field_widget[name=reason]").should("have.class", "o_field_invalid");
      cy.get(".modal .o_field_widget[name=reason] textarea").type(REFUSAL);
      cy.contains(".modal-footer button", "Refuse Move").click();
      cy.get(".modal").should("not.exist");
      readBooking(refused).should((row) => {
        expect([row.status, row.starts_at]).to.deep.equal(["scheduled", rows[0].starts_at]);
        expect([row.requested_start, row.move_refusal_reason]).to.deep.equal([false, REFUSAL]);
      });
      cy.get(".o_field_widget[name=move_refusal_reason]").should("contain", REFUSAL);

      step("The tester takes back the other move");
      cy.signInAs("tester");
      cy.visit(`/odoo/machine-schedule/${takenBack}`);
      cy.get("button[name=action_take_back_move]").click();
      cy.get("button[name=action_take_back_move]").should("not.exist");
      readBooking(takenBack).should((row) => {
        expect([row.starts_at, row.requested_start, row.move_reason]).to.deep.equal([rows[1].starts_at, false, false]);
      });
    });
  });

  it("US-T34 and US-LH14 show the request in Vietnamese", () => {
    const [id] = fixture.bookings;
    withLanguage("demo.tester", "vi_VN").then((previous) => languages.push(previous));
    withLanguage("demo.lab_head", "vi_VN").then((previous) => languages.push(previous));

    step("The tester sees Book Machine ask for a reason to move in Vietnamese");
    cy.signInAs("tester");
    cy.visit(`/odoo/machine-schedule/${id}`);
    cy.contains(".o_form_statusbar button", "Đặt Lịch Máy").click();
    cy.contains(".modal .o_form_label", "Lý do dời lịch").should("be.visible");
    cy.contains(".modal-footer button", "Xin Dời Lịch").should("be.visible");
    cy.screenshot("tester-asks-to-move-vi");
    cy.contains(".modal-footer button", "Hủy").click();
    callAs(ADMIN, "medilab.machine.booking", "read", [[id], ["machine_id"]]).then(([booking]) =>
      askAs(TESTER, booking, fixture.slots[2]),
    );
    cy.reload();
    cy.contains(".o_form_statusbar button", "Rút Yêu Cầu Dời Lịch").should("be.visible");

    step("The Lab Head sees the decision buttons in Vietnamese");
    cy.signInAs("lab_head");
    cy.visit(`/odoo/machine-schedule/${id}`);
    cy.contains(".o_form_statusbar button", "Duyệt Dời Lịch").should("have.class", "btn-success");
    cy.contains(".o_form_statusbar button", "Từ Chối Dời Lịch").should("have.class", "btn-danger").click();
    cy.contains(".modal-footer button", "Từ Chối Dời Lịch").should("be.visible");
    cy.screenshot("lab-head-refuses-move-vi");
  });
});
