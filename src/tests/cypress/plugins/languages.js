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
// The demo users share one password, so a refused sign-in, as cypress/plugins/odoo.js reports it, means the database
// lacks the login.
const MISSING = /^Signing in as .+ failed: the login or password was refused\.$/;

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

  // A login the database lacks is skipped, so the specs that need it fail on their own. A user whose language could
  // not be switched is reported once the other users are switched.
  async function use(lang) {
    const failures = [];
    for (const login of ENGLISH_LOGINS) {
      let user;
      try {
        user = await call({ login, model: "res.users", method: "context_get" });
      } catch (error) {
        if (MISSING.test(error.message)) warn(`${login} is skipped: ${error.message}`);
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
