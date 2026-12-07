import { search } from "../support/form";
import { call, signIn } from "../support/odoo";

// The HPLC results spreadsheet and the CSV run the tester saved from their computer.
const OFFICE_FILE = "HPLC-ket-qua-thang-10.xlsx";
const CSV_FILE = "run-0412.csv";
const COMPLETED_SAMPLE_FILE = "cabbage-results.xlsx";
const FOLDER = "Kết quả HPLC";
const EDITOR_BUTTON = ".o_form_view .o_statusbar_buttons button[name=action_open_editor]";

function fileId(name) {
  return call("medilab.laboratory.file", "search_read", [[["path", "like", name]], ["id"]]).then(([file]) => {
    expect(file, name).to.exist;
    return file.id;
  });
}

function openFromFilesList(name) {
  cy.visit("/odoo/laboratory-files");
  search(name);
  cy.window().then((win) => cy.stub(win, "open").as("open"));
  cy.contains(".o_data_row td", name).click();
  cy.get(".o_form_view").should("be.visible");
  cy.get(".o_form_view .oe_title").should("contain", name);
}

describe("Opening laboratory files from the back office", () => {
  beforeEach(() => {
    signIn("demo.tester");
  });

  it("opens an Office file's form from the Files list, whose Edit Online opens the editor in a new tab", () => {
    fileId(OFFICE_FILE).then((id) => {
      openFromFilesList(OFFICE_FILE);
      cy.get("@open").should("not.have.been.called");
      cy.get(".o_field_widget[name=version_ids] .o_data_row").should("not.be.empty");

      cy.get(EDITOR_BUTTON).should("be.visible").click();

      cy.get("@open").should("have.been.calledOnce");
      cy.get("@open").its("firstCall.args.0").should("contain", `/medilab/laboratory-files/${id}/edit`);
      cy.get("@open").its("firstCall.args.1").should("eq", "_blank");
    });
  });

  it("opens the form of a file that is not edited online, without Edit Online", () => {
    openFromFilesList(CSV_FILE);

    cy.get(EDITOR_BUTTON).should("not.exist");
    cy.get("@open").should("not.have.been.called");
  });

  it("shows a completed sample's result file without Edit Online", () => {
    fileId(COMPLETED_SAMPLE_FILE).then(() => {
      openFromFilesList(COMPLETED_SAMPLE_FILE);

      cy.get(EDITOR_BUTTON).should("not.exist");
      cy.get("@open").should("not.have.been.called");
    });
  });

  it("keeps the form for a file of the Files tab of a folder", () => {
    cy.visit("/odoo/laboratory-folders");
    search(FOLDER);
    cy.contains(".o_data_row td", FOLDER).click();
    cy.contains(".nav-link", "Files").click();
    cy.window().then((win) => cy.spy(win, "open").as("open"));

    cy.contains(".o_field_one2many .o_data_row td", OFFICE_FILE).click();

    cy.get(".o_form_view").should("be.visible");
    cy.get("@open").should("not.have.been.called");
  });
});
