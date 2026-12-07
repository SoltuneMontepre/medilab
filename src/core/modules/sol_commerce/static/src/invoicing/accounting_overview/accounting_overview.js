import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { formatMonetary } from "@web/views/fields/formatters";
import { Overview } from "@sol_laboratory/system/overview/overview";

const TOTAL = "total";

export class AccountingOverview extends Overview {
  static template = "sol_commerce.AccountingOverview";
  static model = "medilab.accounting.overview";

  get sections() {
    return this.state.data.sections;
  }

  get ageTotal() {
    return this.sections.ages.tiles.find((tile) => tile.key === TOTAL);
  }

  get ageTiles() {
    return this.sections.ages.tiles.filter((tile) => tile.key !== TOTAL);
  }

  get isEmpty() {
    return !Object.keys(this.sections).length && !this.state.data.payments.length;
  }

  money(amount) {
    return formatMonetary(amount, { currencyId: user.activeCompany.currency_id });
  }

  async openPayment(paymentId) {
    await this.action.doAction({
      type: "ir.actions.act_window",
      res_model: "account.payment",
      res_id: paymentId,
      views: [[false, "form"]],
    });
  }
}

registry.category("actions").add("sol_commerce.accounting_overview", AccountingOverview);
