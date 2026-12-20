import { callAs, frontendPath, portalPostAs, refAs } from "../../../support/odoo";
import { helper } from "../../../support/steps";

const SALES = "demo.sales";
const HEAD_OF_SALES = "demo.head_of_sales";
const ACCOUNTANT = "demo.accountant";
const LAB_HEAD = "demo.lab_head";
const UNLOCK_REASON = "The customer agreed in writing to testing outside the accreditation scope.";

// Customers that sol_demo seeds, with the portal login of the contact who orders.
export const CUSTOMERS = {
  nuocSach: {
    company: "sol_demo.demo_res_partner_nuoc_sach",
    contact: "sol_demo.demo_res_partner_hoa",
    login: "demo.customer",
  },
  anPhu: {
    company: "sol_demo.demo_res_partner_an_phu",
    contact: "sol_demo.demo_res_partner_an_phu",
    login: "portal.anphu",
  },
};

const STAGES = ["submitted", "claimed", "sent", "accepted", "confirmed", "paid"];

// The next weekday in Vietnam, which the laboratory works, so no order warns of a pickup on a day off.
export function pickupDay(locale = "en-CA") {
  let day = new Date(Date.now() + 86400000);
  const weekday = (date) => date.toLocaleDateString("en-US", { timeZone: "Asia/Ho_Chi_Minh", weekday: "short" });
  while (["Sat", "Sun"].includes(weekday(day))) day = new Date(day.getTime() + 86400000);
  return day.toLocaleDateString(locale, {
    timeZone: "Asia/Ho_Chi_Minh",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  });
}

// Lead twice and E. coli three times on domestic water: Lead needs an acidified polyethylene bottle and E. coli a chilled
// sterile glass bottle, so there are 3 samples: the first two in two sampling groups and the last in one.
export const SAMPLING_LINES = [
  ["sol_demo.demo_test_parameter_lead", 2],
  ["sol_demo.demo_test_parameter_e_coli", 3],
];

// A record given by its external ID or its id.
function recordId(login, reference) {
  return typeof reference === "number" ? cy.wrap(reference, { log: false }) : refAs(login, reference).then(({ id }) => id);
}

// The catalog product of a parameter, given by its external ID or its id.
export const parameterProduct = helper("parameterProduct", function parameterProduct(parameter) {
  return recordId(SALES, parameter)
    .then((id) => callAs(SALES, "product.product", "search", [[["parameter_id", "=", id]]], { limit: 1 }))
    .then(([id]) => id);
});

// The Lab Head unlocks the request's tests outside the accreditation scope, as their customer agreed in writing, so the
// flows that book and measure them can, as the demo data does with the tests it starts.
export const unlockOutsideAccreditation = helper("unlockOutsideAccreditation", function unlockOutsideAccreditation(requestId) {
  return callAs(LAB_HEAD, "medilab.sample.test", "search", [
    [
      ["sample_id.request_id", "=", requestId],
      ["accreditation_locked", "=", true],
    ],
  ]).then((ids) => ids.length && callAs(LAB_HEAD, "medilab.sample.test", "action_unlock_accreditation", [ids, UNLOCK_REASON]));
});

// The latest quotation of an order, as sales reads it.
export function latestQuotation(orderId) {
  return callAs(SALES, "medilab.quotation", "search_read", [[["order_id", "=", orderId]]], {
    fields: ["code", "revision", "status", "payment_request_ids"],
    order: "revision desc",
    limit: 1,
  }).then(([quotation]) => quotation);
}

// The customer adds a catalog item to the cart. Only the card of an item that can be ordered on several sample types
// asks which one it is ordered on; an item offered on one sample type is ordered on it.
export function addToCart(name, sampleType) {
  cy.contains("form h3, .card h3", name)
    .then(($heading) => {
      const $productForm = $heading.closest("form");
      const $form = $productForm.length ? $productForm : $heading.closest(".card").find("form[action$='/catalog/add']");
      cy.wrap($form).should("have.length", 1).within(() => {
        if (sampleType && $form.find("select[name=sample_type_id]").length) {
          cy.get("select[name=sample_type_id]").select(sampleType);
        }
        cy.get("button[type=submit]").click();
      });
    });
}

// The customer goes on from the cart to the order's details, keeping the date chosen in the cart.
export function continueToDetails() {
  cy.contains("button[form=o_medilab_cart_form]", "Continue").click();
  cy.location("pathname").should("match", frontendPath("/cart/details"));
}

// Cancels drafts the customer left on the portal, which would otherwise become their cart.
export const clearCarts = helper("clearCarts", function clearCarts(customer) {
  return refAs(HEAD_OF_SALES, customer.company)
    .then(({ id }) =>
      callAs(HEAD_OF_SALES, "sale.order", "search", [
        [
          ["customer_id", "=", id],
          ["order_status", "=", "draft"],
          ["source", "=", "portal"],
        ],
      ]),
    )
    .then((ids) => ids.length && callAs(HEAD_OF_SALES, "sale.order", "action_sales_cancel", [ids]));
});

function addSample(order, sampleType = "sol_demo.demo_sample_type_domestic_water") {
  let sampleTypeId;
  return refAs(SALES, sampleType)
    .then(({ id }) => {
      sampleTypeId = id;
      return callAs(SALES, "medilab.order.sample", "create", [
        {
          order_id: order.id,
          customer_sample_name: `Domestic water ${order.id}`,
          sample_type_id: id,
          physical_state: "liquid",
        },
      ]);
    })
    .then((sampleId) =>
      callAs(SALES, "sale.order", "read", [[order.id], ["order_line"]]).then(([read]) =>
        callAs(SALES, "sale.order.line", "write", [read.order_line, { sample_id: sampleId, sample_type_id: sampleTypeId }]),
      ),
    );
}

export function currentRequest(order) {
  let id;
  return callAs(SALES, "sale.order", "read", [[order.id], ["payment_request_id"]])
    .then(([read]) => {
      expect(read.payment_request_id, "current payment request").to.be.an("array");
      [id] = read.payment_request_id;
    })
    .then(() => callAs(SALES, "medilab.payment.request", "read", [[id], ["kind", "amount", "remaining_amount", "deadline", "state"]]))
    .then(([paymentRequest]) => paymentRequest);
}

export function requestPaymentPath(order, request) {
  return `/orders/${order.id}/payment-requests/${request.id}/pay`;
}

// The customer reports the bank transfer and the accountant verifies the receipt.
export function payAdvance(order, customer = CUSTOMERS.nuocSach) {
  return currentRequest(order)
    .then((request) => {
      const page = `/orders/${order.id}${request.kind === "advance" ? "/quotation" : ""}`;
      portalPostAs(customer.login, page, requestPaymentPath(order, request), { method: "bank_transfer" });
      return callAs("demo.accountant", "account.payment", "search", [
        [
          ["payment_request_id", "=", request.id],
          ["state", "=", "draft"],
        ],
      ]);
    })
    .then((ids) => {
      expect(ids, "reported transfer").to.have.length(1);
      return callAs("demo.accountant", "account.payment", "action_post", [ids]);
    });
}

// The customer declines the latest quotation on the portal with a reason.
export const declineQuotation = helper("declineQuotation", function declineQuotation(order, reason, customer = CUSTOMERS.nuocSach) {
  return portalPostAs(customer.login, `/orders/${order.id}/quotation`, `/orders/${order.id}/quotation/decline`, { reason });
});

// Sales revises the declined quotation and sends the next revision; the Head of Sales sends one without an advance.
export const reviseQuotation = helper("reviseQuotation", function reviseQuotation(order, { advance = true } = {}) {
  const login = advance ? SALES : HEAD_OF_SALES;
  callAs(login, "sale.order", "action_revise_quotation", [[order.id]]);
  return callAs(login, "sale.order", "action_send_quotation", [[order.id]]);
});

// Sales asks for a bank-transfer advance with the given terms; without an advance the Head of Sales waives it.
function chooseAdvance(step, advance, terms = {}) {
  const login = advance ? SALES : HEAD_OF_SALES;
  step(login, "write", [
    advance
      ? { payment_method: "bank_transfer", advance_mode: "percentage", advance_value: 30, ...terms }
      : { advance_method: "none" },
  ]);
  return login;
}

function queueOrderProgress(order, stage, { customer, advance, sample, sampleType }, step) {
  const reached = (name) => STAGES.indexOf(stage) >= STAGES.indexOf(name);
  if (reached("claimed")) {
    step(SALES, "action_claim");
    if (sample) cy.then(() => addSample(order, sampleType));
    if (stage === "claimed") chooseAdvance(step, advance);
  }
  if (reached("sent")) {
    step(chooseAdvance(step, advance, { advance_mode: "percentage", advance_value: 30 }), "action_send_quotation");
  }
  if (reached("accepted")) {
    if (advance) {
      cy.then(() => payAdvance(order, customer));
    } else {
      cy.then(() => portalPostAs(customer.login, `/orders/${order.id}/quotation`, `/orders/${order.id}/quotation/accept`));
    }
  }
  if (reached("confirmed")) step(SALES, "action_confirm_order");
  if (reached("paid")) cy.then(() => payAdvance(order, customer));
}

// An order for Lead (Pb), or the parameters and quantities of `lines`, taken through every step before `stage` by the
// actor who does it. Without `advance` the Head of Sales sends the quotation and the customer accepts it on the portal.
export const orderAt = helper("orderAt", function orderAt(
  stage,
  { customer = CUSTOMERS.nuocSach, advance = true, sample = true, sampleType, lines = [["sol_demo.demo_test_parameter_lead", 1]] } = {},
) {
  if (!STAGES.includes(stage)) expect(STAGES, "order stage").to.include(stage);
  const order = { model: "sale.order" };
  refAs(SALES, customer.company).then(({ id }) => (order.customerId = id));
  refAs(SALES, customer.contact).then(({ id }) => (order.contactId = id));
  const products = [];
  for (const [xmlId] of lines) {
    parameterProduct(xmlId).then((productId) => products.push(productId));
  }
  cy.then(() =>
    callAs(SALES, "sale.order", "create", [
      {
        customer_id: order.customerId,
        partner_id: order.contactId,
        source: "portal",
        order_status: "submitted",
        collection_method: "drop_off",
        expected_collection_date: pickupDay(),
        order_line: lines.map(([, quantity], index) => [0, 0, { product_id: products[index], product_uom_qty: quantity }]),
      },
    ]),
  ).then((id) => (order.id = id));
  const step = (login, method, args = []) => cy.then(() => callAs(login, "sale.order", method, [[order.id], ...args]));
  queueOrderProgress(order, stage, { customer, advance, sample, sampleType }, step);
  return cy.then(() => order);
});

// The order lines of the samples: each parameter once for each sample type, in the number of samples of the type tested
// for it. An order tests a line on the first samples of its sample type, so those samples list their parameters from
// most to fewest.
function requestLines(samples) {
  const lines = [];
  for (const sampleType of new Set(samples.map((sample) => sample.sampleType))) {
    const typed = samples.filter((sample) => sample.sampleType === sampleType).map((sample) => sample.tests.map((test) => test.parameter));
    typed.slice(1).forEach((parameters, index) => {
      const missing = parameters.filter((parameter) => !typed[index].includes(parameter));
      if (missing.length) expect(missing, "parameters the sample before is not tested for").to.be.empty;
    });
    for (const { parameter, way } of samples.find((sample) => sample.sampleType === sampleType).tests) {
      lines.push({ sampleType, parameter, way, quantity: typed.filter((parameters) => parameters.includes(parameter)).length });
    }
  }
  return lines;
}

// A confirmed test request, made the way the product makes one: Sales takes the order at the counter, the customer pays
// the whole quotation in cash, the accountant confirms the payment and Sales confirms the order, which leaves no payment
// hold on its samples or its report, and the Lab Head unlocks its tests outside the accreditation scope. `customer` is
// the laboratory's customer. Each sample is `{ name, sampleType, state, regulation, tests }` and each of its tests
// `{ parameter, way }`, each record by external ID or id; the regulation may also be a `{ model, id }`, and `way` is the
// way of testing the customer accepts. `returnDate` is the expected return date Sales then records with the customer's
// agreement. Yields the request as `{ model, id, order }`.
export const confirmedRequest = helper("confirmedRequest", function confirmedRequest({ customer, samples, returnDate = false }) {
  const ids = new Map();
  const products = new Map();
  const order = { model: "sale.order" };
  const lines = requestLines(samples);
  const regulation = (sample) => (sample.regulation?.model ? sample.regulation.id : ids.get(sample.regulation)) || false;
  const references = samples.flatMap((sample) => [sample.sampleType, !sample.regulation?.model && sample.regulation]);
  for (const reference of new Set([...references, ...lines.map((line) => line.way)].filter(Boolean))) {
    recordId(SALES, reference).then((id) => ids.set(reference, id));
  }
  for (const parameter of new Set(lines.map((line) => line.parameter))) {
    parameterProduct(parameter).then((id) => products.set(parameter, id));
  }
  recordId(SALES, customer)
    .then((id) => callAs(SALES, "medilab.customer", "read", [[id], ["partner_id"]]))
    .then(([read]) => (order.partnerId = read.partner_id[0]));
  cy.then(() =>
    callAs(
      SALES,
      "sale.order",
      "create",
      [
        {
          customer_id: order.partnerId,
          partner_id: order.partnerId,
          collection_method: "drop_off",
          expected_collection_date: pickupDay(),
          order_line: lines.map((line) => [
            0,
            0,
            {
              product_id: products.get(line.parameter),
              product_uom_qty: line.quantity,
              sample_type_id: ids.get(line.sampleType),
              ...(line.way && { parameter_method_id: ids.get(line.way) }),
            },
          ]),
        },
      ],
      { context: { medilab_sales_order: true } },
    ),
  ).then((id) => (order.id = id));
  cy.then(() =>
    callAs(SALES, "medilab.order.sample", "create", [
      samples.map((sample, index) => ({
        order_id: order.id,
        customer_sample_name: sample.name,
        sample_type_id: ids.get(sample.sampleType),
        physical_state: sample.state || "liquid",
        regulation_id: regulation(sample),
        sequence: 10 * (index + 1),
      })),
    ]),
  );
  const onOrder = (login, method, args = []) => cy.then(() => callAs(login, "sale.order", method, [[order.id], ...args]));
  onOrder(SALES, "write", [{ payment_method: "cash", advance_mode: "full" }]);
  onOrder(SALES, "action_send_quotation");
  cy.then(() => currentRequest(order)).then((asked) => {
    callAs(SALES, "medilab.payment.collection", "create", [{ order_id: order.id, amount: asked.remaining_amount, method: "cash" }]).then((wizard) =>
      callAs(SALES, "medilab.payment.collection", "action_record", [[wizard]]),
    );
    callAs(ACCOUNTANT, "account.payment", "search", [
      [
        ["payment_request_id", "=", asked.id],
        ["state", "=", "draft"],
      ],
    ]).then((payments) => callAs(ACCOUNTANT, "account.payment", "action_post", [payments]));
  });
  onOrder(SALES, "action_confirm_order");
  return onOrder(SALES, "read", [["test_request_id"]]).then(([read]) => {
    const request = { model: "medilab.test.request", id: read.test_request_id[0], order };
    unlockOutsideAccreditation(request.id);
    if (returnDate) {
      callAs(SALES, "medilab.committed.date.change", "create", [
        { request_id: request.id, new_date: returnDate, confirmation: "The customer agreed the date with Sales at the counter." },
      ]);
    }
    return cy.then(() => request);
  });
});

export const REASON = "Giá xét nghiệm chì cao hơn báo giá năm trước.";
