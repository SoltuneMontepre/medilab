const assert = require("node:assert/strict");
const test = require("node:test");
const { demoLanguages, ENGLISH_LOGINS } = require("./languages");

const CUSTOMERS = new Set(["demo.customer", "demo.registered", "demo.subcontractor", "portal.anphu"]);

function userServer(langs, { refused = new Set(), unreachable = new Set(), changedPassword = new Set() } = {}) {
  const writes = [];
  const forgotten = [];
  return {
    writes,
    forgotten,
    forget: (login) => forgotten.push(login),
    async call({ login, model, method, args }) {
      assert.equal(model, "res.users");
      if (!(login in langs) || changedPassword.has(login)) {
        throw new Error(`Signing in as ${login} failed: the login or password was refused.`);
      }
      if (unreachable.has(login)) throw new Error(`Signing in as ${login} failed: the server answered 500.`);
      if (method === "search_count") return args[0][0][2] in langs ? 1 : 0;
      if (method === "context_get") return { uid: ENGLISH_LOGINS.indexOf(login) + 1, lang: langs[login] };
      if (method === "read") return [{ id: args[0][0], share: CUSTOMERS.has(login) }];
      assert.equal(method, "write");
      if (CUSTOMERS.has(login) || refused.has(login)) {
        throw new Error("You are not allowed to modify 'User' (res.users) records.");
      }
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
  const languages = demoLanguages(server.call, server.portalPost, server.forget);

  await languages.useEnglish();
  assert.ok(Object.values(langs).every((lang) => lang === "en_US"));
  assert.deepEqual(
    server.forgotten,
    ENGLISH_LOGINS.filter((login) => !CUSTOMERS.has(login)),
  );

  await languages.useVietnamese();
  assert.ok(Object.values(langs).every((lang) => lang === "vi_VN"));
});

test("a user already in the language is not written", async () => {
  const langs = Object.fromEntries(ENGLISH_LOGINS.map((login) => [login, "en_US"]));
  const server = userServer(langs);

  await demoLanguages(server.call, server.portalPost, server.forget).useEnglish();

  assert.deepEqual(server.writes, []);
});

test("a login the database lacks is skipped with a warning", async () => {
  const missing = ENGLISH_LOGINS.at(-1);
  const present = ENGLISH_LOGINS.slice(0, -1);
  const langs = Object.fromEntries(present.map((login) => [login, "vi_VN"]));
  const server = userServer(langs);
  const warnings = [];

  await demoLanguages(server.call, server.portalPost, server.forget, (message) => warnings.push(message)).useEnglish();

  assert.equal(warnings.length, 1);
  assert.match(warnings[0], new RegExp(missing));
  assert.ok(Object.values(langs).every((lang) => lang === "en_US"));
});

test("a user left in English fails the run once the others are back in Vietnamese", async () => {
  const [refused, ...others] = ENGLISH_LOGINS;
  const langs = Object.fromEntries(ENGLISH_LOGINS.map((login) => [login, "en_US"]));
  const server = userServer(langs, { refused: new Set([refused]) });

  await assert.rejects(demoLanguages(server.call, server.portalPost, server.forget).useVietnamese(), new RegExp(refused));

  assert.equal(langs[refused], "en_US");
  assert.ok(others.every((login) => langs[login] === "vi_VN"));
});

test("a user left in Vietnamese is only warned about", async () => {
  const [refused] = ENGLISH_LOGINS;
  const langs = Object.fromEntries(ENGLISH_LOGINS.map((login) => [login, "vi_VN"]));
  const server = userServer(langs, { refused: new Set([refused]) });
  const warnings = [];

  await demoLanguages(server.call, server.portalPost, server.forget, (message) => warnings.push(message)).useEnglish();

  assert.equal(warnings.length, 1);
  assert.match(warnings[0], new RegExp(refused));
});

test("a user who cannot be looked up fails the restore, unlike a missing one", async () => {
  const [, unreachable, ...rest] = ENGLISH_LOGINS;
  const missing = rest.pop();
  const others = [ENGLISH_LOGINS[0], ...rest];
  const langs = Object.fromEntries([unreachable, ...others].map((login) => [login, "en_US"]));
  const server = userServer(langs, { unreachable: new Set([unreachable]) });
  const warnings = [];
  const languages = demoLanguages(server.call, server.portalPost, server.forget, (message) => warnings.push(message));

  await assert.rejects(languages.useVietnamese(), new RegExp(unreachable));

  assert.equal(warnings.length, 1);
  assert.match(warnings[0], new RegExp(missing));
  assert.ok(others.every((login) => langs[login] === "vi_VN"));
});

test("a user whose sign-in is refused but whom the database has fails the restore", async () => {
  const changed = ENGLISH_LOGINS[1];
  const langs = Object.fromEntries(ENGLISH_LOGINS.map((login) => [login, "en_US"]));
  const server = userServer(langs, { changedPassword: new Set([changed]) });
  const warnings = [];

  await assert.rejects(
    demoLanguages(server.call, server.portalPost, server.forget, (message) => warnings.push(message)).useVietnamese(),
    new RegExp(changed),
  );

  assert.deepEqual(warnings, []);
});
