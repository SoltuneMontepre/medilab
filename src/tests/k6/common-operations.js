// NFR-01: the 95th percentile response time of common operations stays at or below 3 s with 30 concurrent users.
// Each virtual user signs in as a demo user of one role and repeats the lists that role opens most.
import { check } from "k6";
import exec from "k6/execution";
import http from "k6/http";

const URL = __ENV.MEDILAB_URL || "http://localhost:8069";
const DATABASE = __ENV.MEDILAB_DB || "medilab";
const PASSWORD = __ENV.MEDILAB_DEMO_PASSWORD || "demo";

// The lists each role opens: model and domain.
const ROLES = {
  "demo.sales": [
    ["sale.order", []],
    ["res.partner", [["is_company", "=", true]]],
  ],
  "demo.sample_delivery_staff": [
    ["medilab.test.request", []],
    ["medilab.sample", []],
  ],
  "demo.tester": [
    ["medilab.task", []],
    ["medilab.sample.test", []],
  ],
  "demo.head_of_department": [
    ["medilab.task", []],
    ["medilab.test.result", []],
  ],
  "demo.accountant": [
    ["account.move", []],
    ["account.payment", []],
  ],
};
const LOGINS = Object.keys(ROLES);

export const options = {
  // A user stays signed in across iterations, as in the browser.
  noCookiesReset: true,
  scenarios: {
    common: { executor: "constant-vus", vus: 30, duration: __ENV.DURATION || "2m" },
  },
  thresholds: {
    "http_req_duration{operation:common}": ["p(95)<3000"],
    "checks{operation:common}": ["rate==1"],
  },
};

function rpc(path, params, operation) {
  const response = http.post(`${URL}${path}`, JSON.stringify({ jsonrpc: "2.0", method: "call", params }), {
    headers: { "Content-Type": "application/json" },
    tags: { operation, name: path },
  });
  check(response, { "answered without an error": (answer) => answer.status === 200 && !answer.json("error") }, { operation });
  return response;
}

function signIn(login) {
  rpc("/web/session/authenticate", { db: DATABASE, login, password: PASSWORD }, "sign_in");
}

export default function () {
  const login = LOGINS[(exec.vu.idInTest - 1) % LOGINS.length];
  if (exec.vu.iterationInScenario === 0) signIn(login);
  const page = http.get(`${URL}/odoo`, { tags: { operation: "common", name: "/odoo" } });
  check(page, { "web client opens": (answer) => answer.status === 200 }, { operation: "common" });
  for (const [model, domain] of ROLES[login]) {
    rpc(
      `/web/dataset/call_kw/${model}/search_read`,
      { model, method: "search_read", args: [domain], kwargs: { fields: ["display_name"], limit: 80 } },
      "common",
    );
  }
}
