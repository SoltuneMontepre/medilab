import { callAs, refAs } from "./odoo";

const ADMINISTRATOR = "demo.administrator";

// Who in each demo department scans a sample handed over to it.
const DEPARTMENT_RECEIVERS = {
  "sol_demo.demo_hr_department_chemistry": "demo.head_of_department",
  "sol_demo.demo_hr_department_microbiology": "demo.microbiology_tester",
};

// Each department the sample is handed over to scans its label, which puts its testing tasks in the department's queue.
export function receiveInDepartments(sample) {
  return callAs(ADMINISTRATOR, "medilab.sample.handover", "search_read", [[["sample_id", "=", sample.id]]], {
    fields: ["department_id"],
  }).then((handovers) =>
    Object.entries(DEPARTMENT_RECEIVERS).forEach(([department, login]) =>
      refAs(ADMINISTRATOR, department).then(({ id }) => {
        if (handovers.some((handover) => handover.department_id[0] === id)) {
          callAs(login, "medilab.sample.handover", "receive_by_label", [sample.code]);
        }
      }),
    ),
  );
}
