import { callAs } from "../../../support/odoo";
import { confirmedRequest } from "../wf-01-order-to-test-request/setup";

const RECEPTION = "demo.sample_delivery_staff";
export const HEAD = "demo.head_of_chemistry";
export const TESTER = "demo.tester";

// The day two weeks from now in the laboratory, as Odoo stores a date.
function inTwoWeeks() {
  return new Date(Date.now() + 14 * 86400000).toLocaleDateString("en-CA", { timeZone: "Asia/Ho_Chi_Minh" });
}

// A new request, ordered and confirmed as WF-01 does with a return date two weeks away, whose domestic water sample is
// tested for lead, which Chemistry tests; its due date comes from the safety margin.
export function leadTest() {
  return confirmedRequest({
    customer: "sol_demo.demo_customer_an_phu",
    samples: [
      {
        name: `Nước khoáng đổi hạn ${Date.now()}`,
        sampleType: "sol_demo.demo_sample_type_domestic_water",
        tests: [{ parameter: "sol_demo.demo_test_parameter_lead" }],
      },
    ],
    returnDate: inTwoWeeks(),
  })
    .then((request) => callAs(RECEPTION, "medilab.sample.test", "search", [[["sample_id.request_id", "=", request.id]]]))
    .then(([id]) => ({ model: "medilab.sample.test", id }));
}

// Shows the users' screens in English while each test runs, so dates are typed in its format, then gives back their
// languages.
export function inEnglish(...logins) {
  const languages = [];
  beforeEach(() => {
    logins.forEach((login) =>
      callAs(login, "res.users", "search_read", [[["login", "=", login]]], { fields: ["lang"] }).then(([user]) => {
        languages.push({ login, id: user.id, lang: user.lang });
        callAs(login, "res.users", "write", [[user.id], { lang: "en_US" }]);
      }),
    );
  });
  afterEach(() => {
    languages.splice(0).forEach(({ login, id, lang }) => callAs(login, "res.users", "write", [[id], { lang }]));
  });
}
