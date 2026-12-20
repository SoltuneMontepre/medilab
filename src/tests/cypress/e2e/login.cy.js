describe("Login", () => {
  it("shows the login form", () => {
    cy.visit("/web/login");

    cy.get("input[name=login]").should("be.visible");
    cy.get("input[name=password]").should("be.visible");
  });

  it("shows the login form in Vietnamese whatever the browser's language", () => {
    cy.visit("/web/login", { headers: { "Accept-Language": "en-US,en;q=0.9" } });

    cy.get("html").should("have.attr", "lang", "vi-VN");
    cy.contains("button[type=submit]", "Đăng nhập").should("be.visible");
  });

  it("shows the login form in the language of its address", () => {
    cy.visit("/en/web/login");

    cy.get("html").should("have.attr", "lang", "en-US");
    cy.contains("button[type=submit]", "Log in").should("be.visible");
  });

  it("rejects a wrong password", () => {
    cy.visit("/web/login");

    cy.get("input[name=login]").type("admin");
    cy.get("input[name=password]").type("wrong-password{enter}");

    cy.contains("Sai tên đăng nhập/mật khẩu").should("be.visible");
  });

  describe("Demo sessions", () => {
    before(() => cy.signInAs("tester"));

    beforeEach(() => {
      cy.intercept("POST", "/web/login").as("login");
      cy.signInAs("tester");
    });

    it("signs in as the demo tester", () => {
      cy.get(".o_web_client").should("be.visible");
    });

    it("restores the demo tester session between tests without another login", () => {
      cy.get(".o_web_client").should("be.visible");
      cy.get("@login.all").should("have.length", 0);
    });
  });
});
