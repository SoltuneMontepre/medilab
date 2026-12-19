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

function demoLanguages(call, portalPost, warn = console.warn) {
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
    }
  }

  // A login the database lacks is skipped, so the specs that need it fail on their own.
  async function use(lang) {
    for (const login of ENGLISH_LOGINS) {
      try {
        const { uid, lang: current } = await call({ login, model: "res.users", method: "context_get" });
        if (current !== lang) await switchUser(login, uid, current, lang);
      } catch (error) {
        warn(`${login} keeps its language: ${error.message}`);
      }
    }
  }

  return { useEnglish: () => use(ENGLISH), useVietnamese: () => use(VIETNAMESE) };
}

module.exports = { demoLanguages, ENGLISH_LOGINS };
