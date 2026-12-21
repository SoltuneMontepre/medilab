import { callAs, refAs } from "../../../../support/odoo";
import { assignedTest } from "../../../flows/sf-03-change-request/setup";

const TESTER = "demo.tester";
export const ADMINISTRATOR = "demo.administrator";
export const BACKUP_PERSON = "sol_demo.demo_person_backup_signer";
export const HEAD_ROLE = "sol_demo.demo_role_head_of_department";

// Today in the laboratory, as Odoo stores a date.
export function today() {
  return new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Ho_Chi_Minh" });
}

// Takes every role the deputy head holds until a date away, so each test gives the head's role again.
export function clearBackup() {
  return refAs(ADMINISTRATOR, BACKUP_PERSON)
    .then(({ id }) => callAs(ADMINISTRATOR, "medilab.role.grant", "search", [[["person_id", "=", id]]]))
    .then((ids) => ids.length && callAs(ADMINISTRATOR, "medilab.role.grant", "unlink", [ids]));
}

// The administrator gives the deputy head the head of department's role until today.
export function giveBackup() {
  const ids = {};
  refAs(ADMINISTRATOR, BACKUP_PERSON).then(({ id }) => (ids.person = id));
  refAs(ADMINISTRATOR, HEAD_ROLE).then(({ id }) => (ids.role = id));
  return cy.then(() => callAs(ADMINISTRATOR, "medilab.role.grant", "create", [{ person_id: ids.person, role_id: ids.role, date_end: today() }]));
}

// A lead result the tester entered on a received domestic water sample of a confirmed order, which Chemistry tests; sent
// when `sent`.
export function enteredResult({ sent = false } = {}) {
  return refAs(ADMINISTRATOR, "sol_demo.demo_test_parameter_lead")
    .then(({ id }) => assignedTest(id, { name: `Nước khoáng ký dự phòng ${Date.now()}` }))
    .then(({ test }) => callAs(TESTER, "medilab.test.result", "create", [{ sample_test_id: test, value: 0.004 }]))
    .then((id) => {
      const result = { model: "medilab.test.result", id };
      if (!sent) {
        return result;
      }
      return callAs(TESTER, "medilab.test.result", "action_sign", [[id]]).then(() => result);
    });
}
