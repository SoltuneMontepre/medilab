import { callAs, randomId, refAs } from "../../../support/odoo";
import { assignedTest as assignedSampleTest } from "../sf-03-change-request/setup";

export const ADMINISTRATOR = "demo.administrator";
const SALES = "demo.sales";
const LAB_HEAD = "demo.lab_head";
export const HEAD_OF_SALES = "demo.head_of_sales";

// The business demo.customer orders for, and the contact its orders name.
const COMPANY = "sol_demo.demo_res_partner_nuoc_sach";
const CONTACT = "sol_demo.demo_res_partner_hoa";

export const BACKUP_PERSON = "sol_demo.demo_person_backup_signer";
export const REGULATION = "sol_demo.demo_regulation_qcvn_01_1_2024";
// The name of the parameter the main path creates, before its unique suffix.
export const NEW_PARAMETER = "Arsenic (As)";

// A text no earlier run used, so a test finds its own records.
export function unique(text) {
  return `${text} ${randomId().slice(0, 8)}`;
}

function ref(xmlId) {
  return refAs(ADMINISTRATOR, xmlId).then(({ id }) => id);
}

// Cancels the drafts demo.customer left on the portal, which would otherwise become the cart.
export function clearCarts() {
  return refAs(HEAD_OF_SALES, COMPANY)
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
}

// The catalog product of a parameter or a package, as the portal posts it.
export function catalogProduct(field, id) {
  return callAs(ADMINISTRATOR, "product.template", "search", [[[field, "=", id]]], { context: { active_test: false } }).then(([product]) => product);
}

// The Lab Head authorizes the tester for the parameter, so its in-house way is offered.
export function authorizeTester(parameterId) {
  return refAs(LAB_HEAD, "sol_demo.demo_person_tester").then(({ id }) =>
    callAs(LAB_HEAD, "medilab.parameter.authorization", "create", [{ person_id: id, parameter_id: parameterId }]),
  );
}

// The administrator adds a line for the parameter on domestic water with SMEWW 3113B:2023 to the valid demo
// certificate, so customers can order it.
export function accredit(parameterId) {
  const ids = {};
  ref("sol_demo.demo_accreditation_certificate_valid").then((id) => (ids.certificate = id));
  ref("sol_demo.demo_sample_type_domestic_water").then((id) => (ids.water = id));
  callAs(ADMINISTRATOR, "medilab.testing.method", "search", [[["code", "=", "SMEWW 3113B:2023"]]]).then(([id]) => (ids.method = id));
  return cy.then(() =>
    callAs(ADMINISTRATOR, "medilab.accreditation.scope.line", "create", [
      {
        certificate_id: ids.certificate,
        method_id: ids.method,
        parameter_ids: [[6, 0, [parameterId]]],
        sample_type_ids: [[6, 0, [ids.water]]],
      },
    ]),
  );
}

// A heavy metal tested by Chemistry on domestic water in mg/L within 3 working days, whose tester is authorized, which
// is accredited and has no price. Yields `{ id, name }`.
export function unpricedParameter(name) {
  const ids = {};
  ref("sol_demo.demo_parameter_group_heavy_metals").then((id) => (ids.group = id));
  ref("sol_demo.demo_hr_department_chemistry").then((id) => (ids.department = id));
  ref("sol_demo.demo_sample_type_domestic_water").then((id) => (ids.water = id));
  ref("sol_demo.demo_measurement_unit_mg_l").then((id) => (ids.unit = id));
  callAs(ADMINISTRATOR, "medilab.testing.method", "search", [[["code", "=", "SMEWW 3113B:2023"]]]).then(([id]) => (ids.method = id));
  return cy
    .then(() =>
      callAs(ADMINISTRATOR, "medilab.test.parameter", "create", [
        {
          name,
          group_ids: [[6, 0, [ids.group]]],
          main_group_id: ids.group,
          method_ids: [[0, 0, { method_id: ids.method, department_id: ids.department, turnaround_days: 3 }]],
        },
      ]),
    )
    .then((id) => {
      ids.parameter = id;
      return callAs(ADMINISTRATOR, "medilab.parameter.method", "search", [[["parameter_id", "=", id]]]);
    })
    .then(([way]) =>
      callAs(ADMINISTRATOR, "medilab.test.parameter", "write", [
        [ids.parameter],
        { applicability_ids: [[0, 0, { parameter_method_id: way, sample_type_id: ids.water, unit_id: ids.unit, is_default: true }]] },
      ]),
    )
    .then(() => authorizeTester(ids.parameter))
    .then(() => accredit(ids.parameter))
    .then(() => ({ id: ids.parameter, name }));
}

// A heavy metal tested by Chemistry on domestic water in mg/L, with the given price at VAT 10%. Yields `{ id, name, price }`.
export function pricedParameter(name) {
  return unpricedParameter(name).then((parameter) =>
    ref("sol_demo.demo_tax_vat10")
      .then((tax) => callAs(ADMINISTRATOR, "medilab.parameter.price", "create", [{ parameter_id: parameter.id, list_price: 190000, tax_id: tax }]))
      .then(() => ({ ...parameter, price: 190000 })),
  );
}

// A confirmed request of Nước Uống Sạch with one domestic water sample compared with QCVN 01-1:2024/BYT and tested for
// the parameter, received and assigned to the tester. Receiving and assigning belong to WF-02 and WF-03. Yields the
// sample test as `{ model, id }`.
export function assignedTest(parameterId) {
  return assignedSampleTest(parameterId, { name: unique("Nước sinh hoạt"), regulation: REGULATION }).then(({ test }) => ({
    model: "medilab.sample.test",
    id: test,
  }));
}

// A tax of 10% since 2020 and a package of Lead at 280,000 taxed with it, following the regulation of domestic water.
// Yields `{ tax, package, product }` ids.
export function taxedPackage() {
  const ids = {};
  ref("sol_demo.demo_test_parameter_lead").then((id) => (ids.lead = id));
  ref(REGULATION).then((id) => (ids.regulation = id));
  return cy
    .then(() =>
      callAs(ADMINISTRATOR, "medilab.tax", "create", [
        { code: unique("VAT").replace(" ", "-"), name: unique("VAT"), rate_ids: [[0, 0, { rate: 10, valid_from: "2020-01-01" }]] },
      ]),
    )
    .then((tax) => {
      ids.tax = tax;
      return callAs(ADMINISTRATOR, "medilab.service.package", "create", [
        {
          code: unique("PB").replace(" ", "-"),
          name: unique("Lead check"),
          list_price: 280000,
          tax_id: tax,
          regulation_id: ids.regulation,
          line_ids: [[0, 0, { parameter_id: ids.lead }]],
        },
      ]);
    })
    .then((pkg) => {
      ids.package = pkg;
      return callAs(ADMINISTRATOR, "product.product", "search", [[["service_package_id", "=", pkg]]]);
    })
    .then(([product]) => ({ tax: ids.tax, package: ids.package, product }));
}

// A portal order of demo.customer, claimed by demo.sales, who adds the product to it; not quoted yet. Yields `{ model, id }`.
export function claimedOrder(product) {
  const ids = {};
  refAs(SALES, COMPANY).then(({ id }) => (ids.company = id));
  refAs(SALES, CONTACT).then(({ id }) => (ids.contact = id));
  return cy
    .then(() =>
      callAs(SALES, "sale.order", "create", [
        {
          customer_id: ids.company,
          partner_id: ids.contact,
          source: "portal",
          order_status: "submitted",
        },
      ]),
    )
    .then((id) => {
      callAs(SALES, "sale.order", "action_claim", [[id]]);
      return callAs(SALES, "sale.order", "write", [[id], { order_line: [[0, 0, { product_id: product, product_uom_qty: 1 }]] }]).then(() => ({
        model: "sale.order",
        id,
      }));
    });
}

// Takes from the backup signer every role an earlier run or another spec gave, permanent or until a date.
export function clearBackupRoles() {
  return ref(BACKUP_PERSON)
    .then((person) => {
      callAs(ADMINISTRATOR, "medilab.person", "write", [[person], { role_ids: [[5, 0, 0]] }]);
      return callAs(ADMINISTRATOR, "medilab.role.grant", "search", [[["person_id", "=", person]]]);
    })
    .then((grants) => grants.length && callAs(ADMINISTRATOR, "medilab.role.grant", "unlink", [grants]));
}

// Removes the limits the main path added to the regulation of domestic water.
export function clearNewLimits() {
  return ref(REGULATION)
    .then((regulation) =>
      callAs(ADMINISTRATOR, "medilab.regulation.limit", "search", [
        [
          ["regulation_id", "=", regulation],
          ["parameter_id.name", "=like", `${NEW_PARAMETER} %`],
        ],
      ]),
    )
    .then((limits) => limits.length && callAs(ADMINISTRATOR, "medilab.regulation.limit", "unlink", [limits]));
}
