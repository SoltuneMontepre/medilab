import { call, callAs } from "../../../../support/odoo";
import { MENU } from "../../../../support/menus";

const ADMINISTRATOR = "demo.administrator";

describe("Staff screens on phones and tablets", () => {
  beforeEach(() => cy.signInAs("sample_delivery_staff"));

  it("selects a task, switches layouts and opens the sample from its card", () => {
    cy.viewport(430, 932);
    const domain = [
      ["is_mine", "=", true],
      ["status", "in", ["assigned", "in_progress"]],
      ["document_model", "=", "medilab.sample"],
    ];
    call("medilab.task", "search_read", [domain], { fields: ["name", "document_id"], limit: 1 }).then(([task]) => {
      expect(task, "a pending sample task").to.exist;
      cy.visit("/odoo/my-tasks");
      const cards = ".o_list_renderer .o_ml_record_cards";
      cy.get(cards).should("be.visible").and(($table) => {
        expect($table[0].scrollWidth).to.be.at.most($table[0].parentElement.clientWidth + 1);
      });
      cy.contains(cards + " td[name=name]", task.name).closest("tr").find("input[type=checkbox]").check();
      cy.get(".o_selection_container").should("be.visible");
      cy.contains(cards + " td[name=name]", task.name).closest("tr").find("input[type=checkbox]").uncheck();
      cy.get(".o_ml_layout_toggle").click();
      cy.get(".o_list_table thead").should("be.visible");
      cy.get(".o_ml_layout_toggle").click();
      cy.contains(cards + " td[name=name]", task.name).click();
      call("medilab.sample", "read", [[task.document_id], ["code"]]).then(([sample]) => {
        cy.contains(".o_form_view h1", sample.code).should("be.visible");
      });
    });
  });

  it("keeps a fitting tablet table and adapts when its viewport narrows", () => {
    cy.signInAs("administrator");
    cy.viewport(768, 1024);
    cy.visit("/odoo/task-types");
    cy.get(".o_list_table thead").should("be.visible");
    cy.viewport(390, 844);
    cy.get(".o_ml_record_cards").should("be.visible");
    cy.viewport(1440, 900);
    cy.get(".o_list_table thead").should("be.visible");
    cy.get(".o_ml_layout_toggle:visible").should("not.exist");
  });

  it("TC-F1136-1 keeps each sample test's sample code readable on a tablet, and the table on a desktop", () => {
    const clipped = (cell) =>
      [cell, ...cell.querySelectorAll("*")].some(
        (element) =>
          element.scrollWidth > element.clientWidth &&
          cell.ownerDocument.defaultView.getComputedStyle(element).overflowX !== "visible",
      );
    cy.signInAs("tester");
    // A long storage location takes room from the other columns, as one does in the laboratory.
    call("medilab.sample.test", "search_read", [[["is_mine", "=", true], ["status", "not in", ["approved", "cancelled"]]]], {
      fields: ["sample_id"],
      limit: 1,
    }).then(([test]) => {
      expect(test, "an open sample test of the tester").to.exist;
      callAs(ADMINISTRATOR, "medilab.sample", "write", [[test.sample_id[0]], { storage_location: "Fridge 1, shelf 2, box 14 beside the intake bench" }]);
    });
    cy.visit("/odoo/sample-tests");
    for (const width of [900, 950, 1000, 1050, 1100, 1150]) {
      cy.viewport(width, 860);
      cy.get(".o_list_renderer .o_data_row td[name=sample_id]").should(($cells) => {
        expect($cells.length, "sample tests").to.be.at.least(1);
        for (const cell of $cells) {
          expect(clipped(cell), `${cell.textContent.trim()} in full at ${width} px`).to.equal(false);
        }
      });
    }
    cy.viewport(1440, 900);
    cy.get(".o_list_table thead").should("be.visible");
  });

  it("marks the current phone menu entry and opens the original account preferences", () => {
    cy.viewport(430, 932);
    cy.visit("/odoo/my-tasks");
    cy.get(".o_menu_toggle").click();
    cy.get(".o_app_menu_sidebar").within(() => {
      cy.get(`[data-menu-xmlid="${MENU.myTasks}"]`).should("have.attr", "aria-current", "page");
      cy.get(".ml_mobile_apps_switch").click();
      cy.get(`.ml_mobile_apps_grid [data-menu-xmlid="${MENU.tasks}"]`).should("have.attr", "aria-current", "page");
      cy.get(".ml_mobile_apps_switch").click();
      cy.get(`[data-menu-xmlid="${MENU.departmentQueue}"]`).click();
    });
    cy.location("pathname").should("eq", "/odoo/department-queue");
    cy.get(".o_app_menu_sidebar").should("not.exist");
    cy.get(".o_mobile_menu_toggle").click();
    cy.get(".o_burger_menu [data-menu=logout]").should("be.visible");
    cy.get(".ml_mobile_presence_toggle").click();
    cy.get(".o-mail-ImStatusDropdown [role=menuitem]").first().should("be.visible");
    cy.get(".ml_mobile_presence_toggle").click();
    cy.get(".o-mail-ImStatusDropdown").should("not.exist");
    cy.get(".o_burger_menu [data-menu=preferences]").click();
    cy.get(".modal input[name=name], .modal .o_field_widget[name=name] input").should("be.visible");
  });

  it("keeps each app's desktop colour in search results and the phone drawer", () => {
    const colours = ($tiles) => Object.fromEntries($tiles.toArray().map((tile) => [
      tile.dataset.menuXmlid,
      tile.ownerDocument.defaultView.getComputedStyle(tile.querySelector(".ml_app_tile_icon")).backgroundColor,
    ]));
    cy.viewport(1440, 900);
    cy.visit("/odoo/my-tasks");
    cy.get(".o_list_table .o_data_row").first().should("be.visible");
    cy.get(".ml_navbar_apps_btn").click();
    cy.get(".ml_apps_grid .ml_app_tile").then(($tiles) => {
      const desktop = colours($tiles);
      expect(new Set(Object.values(desktop)).size, "desktop palette").to.equal(Math.min(6, $tiles.length));
      const taskTile = `[data-menu-xmlid="${MENU.tasks}"]`;
      const name = $tiles.filter(taskTile).find(".ml_app_tile_name").text().trim();
      cy.get(".ml_apps_search_input").type(name);
      cy.get(`.ml_apps_grid ${taskTile} .ml_app_tile_icon`).should("have.css", "background-color", desktop[MENU.tasks]);
      cy.get(".ml_apps_search_input").type("{esc}");
      cy.viewport(316, 685);
      cy.get(".o_menu_toggle").click();
      cy.get(".ml_mobile_app_heading .ml_app_tile_icon").should("have.css", "background-color", desktop[MENU.tasks]);
      cy.get(".ml_mobile_apps_switch").click();
      cy.get(".ml_mobile_apps_grid .ml_app_tile").should(($mobile) => {
        expect(colours($mobile)).to.deep.equal(desktop);
      });
    });
  });

  it("aligns both drawer headers with the navbar as the page title wraps", () => {
    function expectAlignedHeader(drawer) {
      cy.get(drawer + " .o_sidebar_topbar").should(($bar) => {
        const header = $bar[0];
        const navbar = header.ownerDocument.querySelector("header.o_navbar").getBoundingClientRect();
        const bar = header.getBoundingClientRect();
        const close = header.querySelector(".o_sidebar_close").getBoundingClientRect();
        expect(bar.top, "top edge").to.be.closeTo(navbar.top, 1);
        expect(bar.bottom, "bottom edge").to.be.closeTo(navbar.bottom, 1);
        for (const control of header.querySelectorAll(".o_sidebar_close, .ml_mobile_apps_switch, .o_burger_menu_username, img")) {
          const rect = control.getBoundingClientRect();
          expect(rect.top + rect.height / 2, "vertical centre").to.be.closeTo(navbar.top + navbar.height / 2, 1);
        }
        const avatar = header.querySelector(".o_burger_menu_avatar");
        if (avatar) {
          const image = avatar.getBoundingClientRect();
          expect(image.height, "avatar and close button").to.be.closeTo(close.height, 1);
          expect(image.left - bar.left, "side insets").to.be.closeTo(bar.right - close.right, 1);
        }
      });
    }

    cy.viewport(600, 932);
    cy.visit("/odoo/test-requests");
    cy.get(".o_navbar_breadcrumbs .o_last_breadcrumb_item").should("be.visible");
    cy.get(".o_list_renderer .o_data_row").first().should("be.visible");
    cy.get(".o_mobile_menu_toggle").click();
    expectAlignedHeader(".o_burger_menu");
    cy.viewport(316, 685);
    expectAlignedHeader(".o_burger_menu");
    cy.get(".o_burger_menu .o_sidebar_close").click();
    cy.get(".o_menu_toggle").click();
    expectAlignedHeader(".o_app_menu_sidebar");
    cy.viewport(430, 932);
    expectAlignedHeader(".o_app_menu_sidebar");
    cy.get(".o_app_menu_sidebar .o_sidebar_close").click();
  });

  it("keeps the selection below the navbar and highlights the entire phone card", () => {
    cy.viewport(316, 685);
    cy.visit("/odoo/my-tasks");
    cy.get(".o_ml_record_cards .o_data_row .o_list_record_selector input").first().check();
    cy.get(".o_selection_container").should(($selection) => {
      const doc = $selection[0].ownerDocument;
      const nav = doc.querySelector("header.o_navbar");
      expect(doc.defaultView.getComputedStyle(nav).opacity, "navbar opacity").to.eq("1");
      expect($selection[0].getBoundingClientRect().top).to.be.at.least(nav.getBoundingClientRect().bottom);
      expect(doc.documentElement.scrollWidth).to.be.at.most(doc.documentElement.clientWidth + 1);
    });
    cy.get(".o_ml_record_cards .o_data_row_selected").should(($row) => {
      const win = $row[0].ownerDocument.defaultView;
      expect(win.getComputedStyle($row[0]).backgroundColor).not.to.eq("rgba(0, 0, 0, 0)");
      for (const cell of $row[0].cells) {
        expect(win.getComputedStyle(cell).backgroundColor, cell.getAttribute("name")).to.eq("rgba(0, 0, 0, 0)");
      }
    });
    cy.get(".o_unselect_all").click();
    cy.get(".o_selection_container").should("not.exist");
  });

  it("keeps the layout switch in the toolbar while the table scrolls", () => {
    cy.viewport(718, 996);
    cy.visit("/odoo/test-requests");
    const toggle = ".o_control_panel .o_ml_layout_toggle";
    cy.get(toggle).click();
    cy.get(".o_list_table thead").should("be.visible");
    cy.get(".o_list_renderer").scrollTo("right", { ensureScrollable: false });
    cy.get(toggle).should(($button) => {
      const button = $button[0].getBoundingClientRect();
      const doc = $button[0].ownerDocument;
      const table = doc.querySelector(".o_list_renderer").getBoundingClientRect();
      expect(table.top - button.bottom, "space above the table").to.be.at.least(8);
      expect(button.right).to.be.at.most(doc.documentElement.clientWidth);
    }).click();
    cy.get(".o_ml_record_cards").should("be.visible");
  });

  it("keeps the scan label above the input on a narrow phone", () => {
    cy.viewport(360, 780);
    cy.visit("/odoo/action-sol_laboratory.action_medilab_sample_scan");
    cy.get(".modal input[placeholder='PTN.26.01.0001']").should(($input) => {
      const input = $input[0];
      expect(input.labels[0].getBoundingClientRect().bottom).to.be.at.most(input.getBoundingClientRect().top + 1);
    });
    cy.get(".modal-footer button[name=action_confirm]").should("be.visible");
  });
});

describe("Department queue on a phone", () => {
  it("shows the whole group label and count when collapsing and expanding the queue", () => {
    cy.viewport(316, 685);
    cy.signInAs("sales");
    cy.visit("/odoo/department-queue");
    const cards = ".o_ml_record_cards";
    cy.get(cards + " .o_group_header.o_group_open").first().invoke("attr", "data-group-id").then((id) => {
      const group = `${cards} .o_group_header[data-group-id="${id}"]`;
      const tasks = `${cards} .o_data_row[data-group-id="${id}"]`;
      const expectReadable = ($row) => {
        const heading = $row[0].querySelector(".o_group_name");
        const box = heading.getBoundingClientRect();
        const label = heading.querySelector(".o_group_caret + span");
        expect(label.textContent.trim(), "queue label").not.to.be.empty;
        const count = label.querySelector(".text-muted");
        expect(count.textContent.trim(), "record count").not.to.be.empty;
        for (const element of [label, count]) {
          const text = element.getBoundingClientRect();
          expect(text.top).to.be.at.least(box.top - 1);
          expect(text.bottom).to.be.at.most(box.bottom + 1);
          expect(text.right).to.be.at.most(box.right + 1);
        }
      };

      cy.get(tasks).first().should("be.visible");
      cy.get(group).should(expectReadable).click();
      cy.get(tasks).should("not.exist");
      cy.get(group).should("not.have.class", "o_group_open").and(expectReadable).click();
      cy.get(tasks).first().should("be.visible");
      cy.get(group).should(expectReadable);
    });
  });
});
