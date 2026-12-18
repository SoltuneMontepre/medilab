import { step } from "../../../support/steps";
import { refAs } from "../../../support/odoo";

const LAB_HEAD = "demo.lab_head";
const PLAN = "/web/dataset/call_kw/medilab.planning.board/get_planning_data";
const HOLDING = ["scheduled", "in_progress"];
const WAITING = ["locked", "waiting_sample"];

// The queue's groups in their order and the rule each test of the board's data falls in the first that fits, as the
// scheduling spec's Queue rule lists them.
const GROUPS = [
  ["unbooked", (test) => ["no_slot", "unplanned"].includes(test.stage)],
  ["missed", (test) => test.attention === "missed"],
  ["overrun", (test) => test.attention === "overrun"],
  ["to_book", (test) => !HOLDING.includes(test.booking_status) && !WAITING.includes(test.stage)],
  ["booked", (test) => test.booking_status === "scheduled"],
  ["running", (test) => test.booking_status === "in_progress"],
  ["waiting_sample", (test) => test.stage === "waiting_sample"],
  ["locked", (test) => test.stage === "locked"],
];
const FOLDED = ["waiting_sample", "locked"];

function expectedGroups(queue) {
  const counts = new Map();
  for (const test of queue) {
    const [key] = GROUPS.find(([, fits]) => fits(test));
    counts.set(key, (counts.get(key) || 0) + 1);
  }
  return GROUPS.map(([key]) => key)
    .filter((key) => counts.has(key))
    .map((key) => ({ key, count: counts.get(key) }));
}

// Opens the planning board on the Chemistry department and yields the board's data.
function openChemistryBoard(role) {
  return refAs(LAB_HEAD, "sol_demo.demo_hr_department_chemistry").then((chemistry) => {
    cy.signInAs(role);
    cy.intercept("POST", PLAN).as("plan");
    cy.visit("/odoo/planning-board");
    cy.wait("@plan");
    cy.get("body").then(($body) => {
      const $select = $body.find("select.o_plan_select");
      if (!$select.length || $select.val() === String(chemistry.id)) return;
      cy.wrap($select).select(String(chemistry.id));
      cy.wait("@plan");
    });
    return cy
      .get("@plan")
      .its("response.body.result")
      .then((data) => {
        expect(data.department.id, "the Chemistry board").to.equal(chemistry.id);
        return data;
      });
  });
}

// Checks the groups the queue shows for these tests; a search opens the groups folded at first.
function checkGroups(queue, { searching = false } = {}) {
  const groups = expectedGroups(queue);
  cy.get(".o_plan_group").should("have.length", groups.length);
  groups.forEach(({ key, count }, index) => {
    cy.get(".o_plan_group")
      .eq(index)
      .should("have.attr", "data-group", key)
      .within(() => {
        cy.get(".o_plan_group_head .o_plan_count").should("have.text", String(count));
        const folded = FOLDED.includes(key) && !searching;
        cy.get(".o_plan_group_head").should("have.attr", "aria-expanded", folded ? "false" : "true");
        cy.get(".o_plan_item").should("have.length", folded ? 0 : count);
      });
  });
}

describe("F-62 planning board queue", () => {
  it("US-HD24 groups the head's queue by what they do, one line and one status label per test", () => {
    openChemistryBoard("head_of_chemistry").then(({ queue }) => {
      expect(queue.length, "tests in the Chemistry queue").to.be.greaterThan(0);

      step("The queue shows each nonempty group in order with its count, waiting and locked folded");
      checkGroups(queue);

      step("Each test takes one line with one status label");
      cy.get(".o_plan_item")
        .first()
        .then(($line) => {
          const lineHeight = parseFloat(getComputedStyle($line[0]).lineHeight) || 20;
          cy.get(".o_plan_item").each(($item) => {
            expect($item.find(".o_plan_status"), "one status label").to.have.length(1);
            expect($item.find(".o_plan_item_code strong").text(), "its sample code").not.to.equal("");
            expect($item[0].getBoundingClientRect().height, "one line").to.be.lessThan(lineHeight * 2 + 12);
          });
        });
      cy.get(".o_plan_groups").should(($groups) => {
        expect($groups[0].scrollWidth, "no line wider than the queue").to.be.at.most($groups[0].clientWidth);
      });

      step("A folded group opens on its head and folds again");
      const folded = expectedGroups(queue).find(({ key }) => FOLDED.includes(key));
      if (folded) {
        const head = `.o_plan_group[data-group=${folded.key}] .o_plan_group_head`;
        cy.get(head).click();
        cy.get(`.o_plan_group[data-group=${folded.key}] .o_plan_item`).should("have.length", folded.count);
        cy.get(head).click();
        cy.get(head).should("have.attr", "aria-expanded", "false");
      }

      step("Selecting a line opens its details");
      cy.get(".o_plan_item")
        .first()
        .then(($item) => {
          const code = $item.find(".o_plan_item_code strong").text();
          cy.wrap($item).click();
          cy.get(".o_plan_drawer h2").should("have.text", code);
          cy.wrap($item).should("have.class", "o_plan_selected");
        });
      cy.get(".o_plan_groups").should(($groups) => {
        expect($groups[0].scrollWidth, "no line wider than the queue beside the details").to.be.at.most($groups[0].clientWidth);
      });

      step("The Unassigned filter and a search keep the groups and their counts, and a search opens a folded group");
      const unassigned = queue.filter((test) => !test.tester_id);
      cy.contains(".o_plan_filters button", /^(Unassigned|Chưa giao)/).click();
      checkGroups(unassigned);
      cy.contains(".o_plan_filters button", /^(All|Tất cả)/).click();
      const inFolded = queue.find((test) => FOLDED.includes(GROUPS.find(([, fits]) => fits(test))[0]));
      const searched = inFolded || queue[0];
      cy.get(".o_plan_search input").type(searched.code);
      checkGroups(
        queue.filter((test) => test.code === searched.code),
        { searching: true },
      );
      cy.contains(".o_plan_item", searched.code).should("be.visible");
    });
  });

  it("US-HD24 opens Book Machine when a line is dragged onto a machine linked to its method", () => {
    openChemistryBoard("head_of_chemistry").then(({ queue, machines }) => {
      const test = queue.find((item) => item.booking_status === "proposed" && machines.some((machine) => item.machine_ids.includes(machine.id)));
      expect(test, "a queued test the head can drag").to.exist;
      const machine = machines.find((item) => test.machine_ids.includes(item.id));

      step("The head drags the test's line onto a linked machine");
      const dataTransfer = new DataTransfer();
      cy.get(`.o_plan_item[data-test-id=${test.id}]`).should("have.attr", "draggable", "true").trigger("dragstart", { dataTransfer });
      cy.contains(".o_plan_gantt_row", machine.name).find(".o_plan_gantt_track").as("track");
      cy.get("@track").trigger("dragover", "center", { dataTransfer });
      cy.get("@track").find(".o_plan_ghost").should("exist");
      cy.get("@track").trigger("drop", "center", { dataTransfer });

      step("Book Machine opens on that machine");
      cy.get(".modal:visible").within(() => {
        cy.get("[name=machine_id] input").should("have.value", machine.name);
        cy.get(".modal-header .btn-close").click();
      });
      cy.get(".modal:visible").should("not.exist");
    });
  });

  it("US-LH12 shows the Lab Head the same groups on the Chemistry board", () => {
    openChemistryBoard("lab_head").then(({ queue }) => {
      checkGroups(queue);
    });
  });
});
