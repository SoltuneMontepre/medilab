import { callAs } from "./odoo";

const ADMINISTRATOR = "demo.administrator";

// The time zone in which the screens of a user show times.
export function displayZone(login) {
  return callAs(ADMINISTRATOR, "res.users", "search_read", [[["login", "=", login]]], { fields: ["tz"] }).then(([user]) => {
    expect(user.tz, `the display timezone of ${login}`).to.be.a("string").and.not.be.empty;
    return user.tz;
  });
}

// The date and time on a user's clock for an Odoo UTC value, as the calendar labels its days and slots.
export function wallClock(value, zone) {
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: zone,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(new Date(`${value}Z`));
  const clock = Object.fromEntries(parts.map(({ type, value: part }) => [type, part]));
  return { date: `${clock.year}-${clock.month}-${clock.day}`, time: `${clock.hour}:${clock.minute}:00` };
}

// Moves the open week calendar on to the week of a later Odoo UTC value, whichever day the user's weeks start on.
export function showWeekOf(value, zone) {
  const { date } = wallClock(value, zone);
  cy.get(".fc-col-header-cell[data-date]")
    .first()
    .invoke("attr", "data-date")
    .then((weekStart) => {
      const weeks = Math.floor((Date.parse(`${date}T00:00:00Z`) - Date.parse(`${weekStart}T00:00:00Z`)) / (7 * 86400000));
      Cypress._.times(weeks, () => cy.get(".o_calendar_button_next").click());
    });
  return cy.get(`.fc-col-header-cell[data-date="${date}"]`).should("exist");
}
