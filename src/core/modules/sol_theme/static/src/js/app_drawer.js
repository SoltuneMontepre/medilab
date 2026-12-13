import { NavBar } from "@web/webclient/navbar/navbar";
import { patch } from "@web/core/utils/patch";
import { useBus } from "@web/core/utils/hooks";
import { proxy, signal, useEffect, useOnChange } from "@odoo/owl";

const APP_ICONS_BY_XMLID = {
  "sol_laboratory.menu_laboratory_root": "mdi:flask",
  "sol_laboratory.menu_master_data_root": "mdi:database",
  "sol_laboratory.menu_reports_root": "mdi:chart-bar",
  "sol_laboratory.menu_audit_root": "mdi:history",
  "sol_laboratory.menu_tasks_root": "mdi:clipboard-check",
  "sol_commerce.menu_accounting_root": "mdi:receipt-text-outline",
  "sale.sale_menu_root": "mdi:handshake",
  "sol_laboratory.menu_jobs": "mdi:clock-outline",
  "spreadsheet_dashboard.spreadsheet_dashboard_menu_root": "mdi:view-dashboard",
  "purchase.menu_purchase_root": "mdi:truck-delivery",
  "stock.menu_stock_root": "mdi:package-variant",
  "hr.menu_hr_root": "mdi:account-group",
  "base.menu_administration": "mdi:cog",
  "base.menu_management": "mdi:apps",
};

const APP_ICONS_BY_MODULE = {
  laboratory: "mdi:flask",
  commerce: "mdi:cart-outline",
  inventory: "mdi:package-variant",
  mail: "mdi:message-text",
  contacts: "mdi:account-group",
  calendar: "mdi:calendar",
  account: "mdi:receipt-text-outline",
  base: "mdi:apps",
};

function sectionMatchesAction(section, actionId, actionPath) {
  if (!section) {
    return false;
  }
  if (actionId && section.actionID == actionId) {
    return true;
  }
  if (actionPath && section.actionPath === actionPath) {
    return true;
  }
  return (section.childrenTree || []).some((child) => sectionMatchesAction(child, actionId, actionPath));
}

// Lowercases and strips Vietnamese accents so "kho" matches "Kho" and "don" matches "Đơn".
function normalizeSearch(text) {
  return (text || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/đ/gi, "d").toLowerCase().trim();
}

patch(NavBar.prototype, {
  setup() {
    super.setup();
    this.appDrawer = proxy({ open: false, query: "" });
    this.appSearchRef = signal.ref();
    this.navHighlight = proxy({ actionId: false, actionPath: false });
    this.syncNavHighlight();
    useBus(this.env.bus, "ACTION_MANAGER:UI-UPDATED", () => this.syncNavHighlight());
    // Both mobile drawers are mounted on the body. The navbar can grow when its title wraps.
    useEffect(() => {
      const navbar = this.root();
      if (!navbar) return;
      const { body } = navbar.ownerDocument;
      const observer = new ResizeObserver(([entry]) => {
        body.style.setProperty("--ml-navbar-block-size", `${entry.borderBoxSize[0].blockSize}px`);
      });
      observer.observe(navbar, { box: "border-box" });
      return () => {
        observer.disconnect();
        body.style.removeProperty("--ml-navbar-block-size");
      };
    });
    useOnChange(
      () => [this.appDrawer.open, this.appSearchRef()],
      (open, search) => {
        if (open) {
          search?.focus();
        }
      },
    );
  },

  get filteredApps() {
    const query = normalizeSearch(this.appDrawer.query);
    const apps = this.menuService.getApps();
    return query ? apps.filter((app) => normalizeSearch(app.name).includes(query)) : apps;
  },

  // Use the full desktop order even when search hides some tiles.
  get appTints() {
    return new Map(this.menuService.getApps().map((app, index) => [app.id, (index % 6) + 1]));
  },

  get currentAppId() {
    return this.menuService.getCurrentApp()?.id;
  },

  syncNavHighlight() {
    const action = this.actionService.currentController?.action;
    this.navHighlight.actionId = action?.id || false;
    this.navHighlight.actionPath = action?.path || false;
  },

  isSectionActive(section) {
    return sectionMatchesAction(section, this.navHighlight.actionId, this.navHighlight.actionPath);
  },

  getAppIcon(app) {
    const xmlid = (app?.xmlid || "").toLowerCase();
    return APP_ICONS_BY_XMLID[xmlid] || APP_ICONS_BY_MODULE[xmlid.split(".")[0]] || "mdi:apps";
  },

  toggleAppDrawer() {
    this.appDrawer.query = "";
    this.appDrawer.open = !this.appDrawer.open;
  },

  closeAppDrawer() {
    this.appDrawer.open = false;
  },

  onAppDrawerKeydown(ev) {
    if (ev.key === "Escape") {
      ev.stopPropagation();
      this.closeAppDrawer();
    } else if (ev.key === "Enter" && ev.target === this.appSearchRef() && this.filteredApps.length) {
      ev.preventDefault();
      this.onAppDrawerClick(this.filteredApps[0]);
    }
  },

  async onAppDrawerClick(app) {
    this.closeAppDrawer();
    await this.menuService.selectMenu(app);
  },

  onNavBarDropdownItemSelection(menu) {
    this.closeAppDrawer();
    if (menu) {
      this.menuService.selectMenu(menu);
    }
  },
});
