// The demo users start in Vietnamese. The specs read these users' screens in English, so a run switches them to
// English, as each would in their preferences, and back to Vietnamese when it ends.
const ENGLISH_LOGINS = [
  "demo.administrator",
  "demo.head_of_sales",
  "demo.accountant",
  "demo.sample_delivery_staff",
  "demo.tester",
  "demo.chemistry_tester",
  "demo.gc_tester",
  "demo.backup_signer",
  "demo.microbiology_tester",
  "demo.head_of_chemistry",
  "demo.head_of_microbiology",
  "demo.lab_head",
  "demo.subcontractor",
  "demo.customer",
  "demo.registered",
  "demo.auditor",
  "demo.unlinked",
  "portal.anphu",
];
const ENGLISH = "en_US";
const VIETNAMESE = "vi_VN";
const SETTINGS = "/my/settings";
// A sign-in Odoo refused, as cypress/plugins/odoo.js reports it: the database may lack the login, or its password changed.
const REFUSED = /^Signing in as .+ failed: the login or password was refused\.$/;
// The demo administrator confirms which logins the database lacks.
const ADMINISTRATOR = "demo.administrator";

function demoLanguages(call, portalPost, forget, warn = console.warn) {
  // A staff member writes their language in their preferences; a customer, who may not write their user record,
  // switches it on the portal's settings page.
  async function switchUser(login, uid, current, lang) {
    const user = await call({ login, model: "res.users", method: "read", args: [[uid], ["share"]] });
    if (user[0].share) {
      // The portal redirects a page without a language to the address of the user's language, other than English.
      const page = current === ENGLISH ? SETTINGS : `/${current.split("_")[0]}${SETTINGS}`;
      await portalPost({ login, page, path: "/my/language", form: { lang, redirect: SETTINGS } });
    } else {
      await call({ login, model: "res.users", method: "write", args: [[uid], { lang }] });
      // The kept session still reads the former language; the next call signs in again in the new one.
      forget(login);
    }
  }

  // Whether a refused login is one the database lacks; an answer the administrator cannot give counts as no.
  async function lacks(login, error) {
    if (!REFUSED.test(error.message) || login === ADMINISTRATOR) return false;
    try {
      const domain = [["login", "=", login]];
      const count = await call({
        login: ADMINISTRATOR,
        model: "res.users",
        method: "search_count",
        args: [domain],
        kwargs: { context: { active_test: false } },
      });
      return count === 0;
    } catch {
      return false;
    }
  }

  // A login the database lacks is skipped, so the specs that need it fail on their own. A user whose language could
  // not be switched is reported once the other users are switched.
  async function use(lang) {
    const failures = [];
    for (const login of ENGLISH_LOGINS) {
      let user;
      try {
        user = await call({ login, model: "res.users", method: "context_get" });
      } catch (error) {
        if (await lacks(login, error)) warn(`${login} is skipped: the database lacks it.`);
        else failures.push(`${login}: ${error.message}`);
        continue;
      }
      if (user.lang === lang) continue;
      try {
        await switchUser(login, user.uid, user.lang, lang);
      } catch (error) {
        failures.push(`${login}: ${error.message}`);
      }
    }
    if (failures.length) throw new Error(`These users keep their language:\n${failures.join("\n")}`);
  }

  // A user left in Vietnamese fails only the specs that read their screens; a user left in English fails the run.
  return {
    useEnglish: () => use(ENGLISH).catch((error) => warn(error.message)),
    useVietnamese: () => use(VIETNAMESE),
  };
}

module.exports = { demoLanguages, ENGLISH_LOGINS };
