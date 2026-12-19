const assert = require("node:assert/strict");
const test = require("node:test");
const { demoLanguages, ENGLISH_LOGINS } = require("./languages");

const CUSTOMERS = new Set(["demo.customer", "demo.registered", "demo.subcontractor", "portal.anphu"]);

function userServer(langs) {
  const writes = [];
  return {
    writes,
    async call({ login, model, method, args }) {
      assert.equal(model, "res.users");
      if (!(login in langs)) throw new Error(`Signing in as ${login} failed.`);
      if (method === "context_get") return { uid: ENGLISH_LOGINS.indexOf(login) + 1, lang: langs[login] };
      if (method === "read") return [{ id: args[0][0], share: CUSTOMERS.has(login) }];
      assert.equal(method, "write");
      if (CUSTOMERS.has(login)) throw new Error("You are not allowed to modify 'User' (res.users) records.");
      writes.push(login);
      langs[login] = args[1].lang;
      return true;
    },
    async portalPost({ login, page, path, form }) {
      assert.ok(CUSTOMERS.has(login));
      assert.equal(page, langs[login] === "en_US" ? "/my/settings" : "/vi/my/settings");
      assert.equal(path, "/my/language");
      writes.push(login);
      langs[login] = form.lang;
      return { status: 303, location: form.redirect };
    },
  };
}

test("a run reads the listed users' screens in English and gives them Vietnamese back", async () => {
  const langs = Object.fromEntries(ENGLISH_LOGINS.map((login) => [login, "vi_VN"]));
  const server = userServer(langs);
  const languages = demoLanguages(server.call, server.portalPost);

  await languages.useEnglish();
  assert.ok(Object.values(langs).every((lang) => lang === "en_US"));

  await languages.useVietnamese();
  assert.ok(Object.values(langs).every((lang) => lang === "vi_VN"));
});

test("a user already in the language is not written", async () => {
  const langs = Object.fromEntries(ENGLISH_LOGINS.map((login) => [login, "en_US"]));
  const server = userServer(langs);

  await demoLanguages(server.call, server.portalPost).useEnglish();

  assert.deepEqual(server.writes, []);
});

test("a login the database lacks is skipped with a warning", async () => {
  const [missing, ...present] = ENGLISH_LOGINS;
  const langs = Object.fromEntries(present.map((login) => [login, "vi_VN"]));
  const server = userServer(langs);
  const warnings = [];

  await demoLanguages(server.call, server.portalPost, (message) => warnings.push(message)).useEnglish();

  assert.equal(warnings.length, 1);
  assert.match(warnings[0], new RegExp(missing));
  assert.ok(Object.values(langs).every((lang) => lang === "en_US"));
});
