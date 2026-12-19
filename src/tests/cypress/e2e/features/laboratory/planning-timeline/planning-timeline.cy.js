import { refAs } from "../../../../support/odoo";
import { step } from "../../../../support/steps";

const PLAN = "/web/dataset/call_kw/medilab.planning.board/get_planning_data";
const BOOK = "/web/dataset/call_kw/medilab.planning.board/action_book_slot";
const ROW = ".o_plan_gantt_row";
const BUSY_TOGGLE = ".o_plan_busy_toggle input";

// Opens the Chemistry planning board as the demo user and yields what the board read.
function openChemistryBoard(role) {
  return refAs("demo.administrator", "sol_demo.demo_hr_department_chemistry").then((chemistry) => {
    cy.signInAs(role);
    cy.intercept("POST", PLAN).as("plan");
    cy.visit("/odoo/planning-board");
    cy.wait("@plan");
    // The Lab Head's board opens on the first department with testers; Chemistry may be it.
    cy.get("body").then(($body) => {
      const $select = $body.find("select.o_plan_select");
      if ($select.length && $select.val() !== String(chemistry.id)) {
        cy.wrap($select).select(String(chemistry.id));
        cy.wait("@plan");
      }
    });
    return cy.get("@plan").its("response.body.result").then((data) => {
      expect(data.department.id, "the Chemistry board").to.equal(chemistry.id);
      return data;
    });
  });
}

// The timeline row of the machine or tester of that name.
function rowOf(name) {
  return cy.get(`${ROW} .o_plan_gantt_name strong`).filter((_index, element) => element.textContent.trim() === name).closest(ROW);
}

function shownNames() {
  return cy.get("body").then(($body) => $body.find(`${ROW} .o_plan_gantt_name strong`).toArray().map((element) => element.textContent.trim()));
}

describe("Planning board timeline", () => {
  it("TC-F1107-1 folds the idle machines of the Chemistry board into one line and lists each late booking on its machine", () => {
    step("The head of Chemistry opens the planning board");
    openChemistryBoard("head_of_chemistry").then((data) => {
      cy.get(BUSY_TOGGLE).should("be.checked");
      const machines = new Map(data.machines.map((machine) => [machine.id, machine]));
      const late = data.late.filter((booking) => machines.has(booking.machine_id));
      expect(late, "late bookings on the Chemistry machines").to.not.be.empty;

      step("Each late booking shows in the Late column of its machine's row");
      cy.contains(".o_plan_late_head", /^(Late|Trễ hạn)$/).should("be.visible");
      for (const booking of late) {
        rowOf(machines.get(booking.machine_id).name)
          .find(".o_plan_late_chip")
          .filter((_index, element) => element.textContent.trim() === booking.code.split(".").pop())
          .should("have.length.at.least", 1)
          .and("have.attr", "draggable", "false");
      }

      step("A machine row names the machine on one line, with its code on hover");
      const machine = machines.get(late[0].machine_id);
      rowOf(machine.name).find(".o_plan_gantt_name strong").should("have.attr", "title").and("contain", machine.code);
      rowOf(machine.name).find(".o_plan_gantt_name small").should("not.exist");

      step("The idle machines fold into one line that counts them");
      shownNames().then((names) => {
        const idle = data.machines.filter((item) => !names.includes(item.name));
        expect(idle, "idle machines").to.not.be.empty;
        cy.get(".o_plan_idle strong").invoke("text").should("match", new RegExp(`^${idle.length}\\b`));
        cy.get(".o_plan_idle span").should("have.attr", "title", idle.map((item) => item.name).join(", "));
      });

      step("Selecting a late booking shows its details");
      rowOf(machine.name).find(".o_plan_late_chip").first().click();
      cy.get(".o_plan_drawer").should("contain", late[0].code);

      step("The legend shows four entries until Legend shows the rest");
      cy.get(".o_plan_legend li").should("have.length", 4);
      cy.get(".o_plan_legend button").click();
      cy.get(".o_plan_legend li").should("have.length", 10);
    });
  });

  it("TC-F1107-2 lists every machine once Only machines with work is off, keeps the choice for the session, and folds idle testers too", () => {
    openChemistryBoard("head_of_chemistry").then((data) => {
      step("Turning the toggle off lists every machine");
      cy.get(BUSY_TOGGLE).uncheck();
      cy.get(".o_plan_idle").should("not.exist");
      cy.get(ROW).should("have.length", data.machines.length);

      step("The board opened again keeps the choice");
      cy.reload();
      cy.wait("@plan");
      cy.get(BUSY_TOGGLE).should("not.be.checked");
      cy.get(ROW).should("have.length", data.machines.length);

      step("Show on the idle line lists them as the toggle does");
      cy.get(BUSY_TOGGLE).check();
      cy.get(".o_plan_idle").should("be.visible");
      cy.get(".o_plan_idle button").click();
      cy.get(BUSY_TOGGLE).should("not.be.checked");
      cy.get(ROW).should("have.length", data.machines.length);

      step("By tester, the testers without a booking fold the same way");
      cy.get(BUSY_TOGGLE).check();
      cy.contains(".o_plan_segment button", /^\s*(Testers|Thử nghiệm viên)\s*$/).click();
      cy.get(".o_plan_busy_toggle").invoke("text").should("match", /testers|thử nghiệm viên/i);
      shownNames().then((names) => {
        const idle = data.people.filter((person) => !names.includes(person.name));
        if (idle.length) {
          cy.get(".o_plan_idle strong").invoke("text").should("match", new RegExp(`^${idle.length}\\b`));
        } else {
          cy.get(".o_plan_idle").should("not.exist");
        }
        expect(names.length + idle.length, "every tester listed or folded").to.equal(data.people.length);
      });
    });
  });

  it("TC-F1107-3 still opens Book Machine when a queued test is dragged onto a machine row, an idle one included", () => {
    openChemistryBoard("head_of_chemistry").then((data) => {
      const usable = new Map(data.machines.filter((machine) => machine.status === "in_use").map((machine) => [machine.id, machine]));
      const test = data.queue.find((item) => item.booking_status === "proposed" && item.machine_ids.some((id) => usable.has(id)));
      expect(test, "a queued test the plan proposes").to.exist;
      const linked = test.machine_ids.filter((id) => usable.has(id)).map((id) => usable.get(id));
      const dataTransfer = new DataTransfer();

      step("The head drags the test's line over a machine linked to its method, which shows while it is dragged");
      shownNames().as("before");
      cy.get(".o_plan_search input").type(`${test.code} ${test.parameter}`);
      cy.get(`.o_plan_item[data-test-id=${test.id}]`).trigger("dragstart", { dataTransfer });
      cy.get("@before").then((before) => {
        // An idle machine folded before the drag shows as a row while the test is dragged.
        const idle = linked.find((item) => !before.includes(item.name));
        cy.wrap(idle || linked[0]).as("machine");
      });
      cy.get("@machine").then((machine) => {
        rowOf(machine.name).should("have.class", "o_plan_drop_ok");
        rowOf(machine.name).find(".o_plan_gantt_track").trigger("dragover", "center", { dataTransfer });
        rowOf(machine.name).find(".o_plan_ghost").should("be.visible");

        step("Dropping opens Book Machine on that machine");
        cy.intercept("POST", BOOK).as("book");
        rowOf(machine.name).find(".o_plan_gantt_track").trigger("drop", "center", { dataTransfer });
        cy.wait("@book").its("request.body.params.kwargs.machine_id").should("equal", machine.id);
        cy.get(".modal:visible").within(() => {
          cy.get(".o_field_widget[name=machine_id] input").should("have.value", machine.name);
          cy.get(".modal-footer button").contains(/^(Discard|Hủy bỏ)$/).click();
        });
        cy.get(".modal").should("not.exist");
      });
    });
  });

  it("TC-F1107-4 lets only the Lab Head drag a missed booking out of the Late column", () => {
    openChemistryBoard("lab_head").then((data) => {
      const missed = data.late.find((booking) => {
        const test = data.queue.find((item) => item.id === booking.test_id);
        return !booking.overrun && test && test.ways_out.includes("reschedule");
      });
      expect(missed, "a missed booking the Lab Head may reschedule").to.exist;
      const machine = data.machines.find((item) => item.id === missed.machine_id);
      const dataTransfer = new DataTransfer();
      const chip = () =>
        rowOf(machine.name)
          .find(".o_plan_late_chip[draggable=true]")
          .filter((_index, element) => element.textContent.trim() === missed.code.split(".").pop())
          .first();

      step("Dragging it, only its own machine takes it, to reschedule at the earliest free slot");
      chip().trigger("dragstart", { dataTransfer });
      rowOf(machine.name).should("have.class", "o_plan_drop_ok").find(".o_plan_hint").should("be.visible");
      cy.get(`${ROW}.o_plan_drop_no`).should("not.be.empty");
      chip().trigger("dragend", { dataTransfer });
      cy.get(`${ROW}.o_plan_drop_ok`).should("not.exist");
    });
  });
});
