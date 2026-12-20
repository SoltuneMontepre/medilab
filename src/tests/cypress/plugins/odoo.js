// Odoo sessions of the logins tests act as, kept for the whole run, so building a test's records
// never changes the browser's session or reloads the back office.

const { settingsTasks } = require("./settings");
const { DEMO_SECRET, nextSigningCode, skipSigningStep } = require("./signing");

const SIGNING_CONFIRMATION = "medilab.signing.confirmation";
const CONFIRMATION_REQUIRED = "odoo.addons.sol_laboratory.services.signing_confirmation.SigningConfirmationRequired";

function sessionCookie(response, current) {
  const cookie = response.headers.getSetCookie().find((value) => value.startsWith("session_id="));
  return cookie ? cookie.split(";")[0] : current;
}

function csrfToken(html, page) {
  const token = html.match(/csrf_token: "([^"]+)"/) || html.match(/name="csrf_token" value="([^"]+)"/);
  if (!token) {
    throw new Error(`No CSRF token on ${page}.`);
  }
  return token[1];
}

function odooTasks(baseUrl, password) {
  const sessions = new Map();

  async function request(cookie, path, init = {}) {
    const response = await fetch(new URL(path, baseUrl), {
      ...init,
      headers: { ...init.headers, ...(cookie && { Cookie: cookie }) },
      redirect: "manual",
    });
    return { response, cookie: sessionCookie(response, cookie) };
  }

  async function signIn(login) {
    const page = await request(null, "/web/login");
    const body = new URLSearchParams({ login, password, csrf_token: csrfToken(await page.response.text(), "/web/login") });
    const signedIn = await request(page.cookie, "/web/login", { method: "POST", body });
    const { status } = signedIn.response;
    if (status !== 303 && status !== 302) {
      // Odoo answers a login or password it refuses with the sign-in page again.
      const reason = status === 200 ? "the login or password was refused" : "the server answered " + status;
      throw new Error(`Signing in as ${login} failed: ${reason}.`);
    }
    return signedIn.cookie;
  }

  function session(login) {
    if (!sessions.has(login)) {
      const signingIn = signIn(login);
      signingIn.catch(() => sessions.delete(login));
      sessions.set(login, signingIn);
    }
    return sessions.get(login);
  }

  // A request in the login's session, keeping the cookie Odoo may rotate on the way.
  async function requestAs(login, path, init) {
    const { response, cookie } = await request(await session(login), path, init);
    sessions.set(login, Promise.resolve(cookie));
    return response;
  }

  async function call({ login, model, method, args = [], kwargs = {} }, retried = false) {
    const response = await requestAs(login, `/web/dataset/call_kw/${model}/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", method: "call", params: { model, method, args, kwargs } }),
    });
    const reply = await response.json();
    if (reply.error) {
      if (reply.error.data?.name === "odoo.http.SessionExpiredException" && !retried) {
        sessions.delete(login);
        return call({ login, model, method, args, kwargs }, true);
      }
      const error = new Error(`${login}: ${model}.${method} failed: ${reply.error.data?.message ?? reply.error.message}`);
      error.name = reply.error.data?.name || "OdooRPCError";
      throw error;
    }
    // A task must not yield undefined.
    return reply.result ?? null;
  }

  // Odoo keeps the last code each person used, which an earlier run or spec may have taken ahead of this run's count;
  // a replayed code is answered once with the next one, as the person would wait for it.
  async function confirmStep(login, stepId, label, retried = false) {
    const step = { login, model: SIGNING_CONFIRMATION };
    const code = await nextSigningCode(DEMO_SECRET, login);
    await call({ ...step, method: "write", args: [[stepId], { code }] });
    const confirmed = await call({ ...step, method: "action_confirm", args: [[stepId]] });
    if (confirmed?.res_model === SIGNING_CONFIRMATION) {
      const [{ error }] = await call({ ...step, method: "read", args: [[stepId], ["error"]] });
      if (!retried && String(error).includes("already used")) {
        skipSigningStep(DEMO_SECRET, login);
        return confirmStep(login, confirmed.res_id || stepId, label, true);
      }
      throw new Error(`${login}: ${label} refused the signing code: ${error}`);
    }
    return confirmed;
  }

  // Opens the login's signing window through a standalone confirmation step, without changing their kept signature.
  async function openSigningWindow(login) {
    const id = await call({ login, model: SIGNING_CONFIRMATION, method: "create", args: [{}] });
    await confirmStep(login, id, "opening the signing window");
  }

  // A call that signs enters the demo signing code when Odoo asks for one, as the person would.
  async function callSigning(params) {
    let result;
    try {
      result = await call(params);
    } catch (error) {
      if (error.name !== CONFIRMATION_REQUIRED) throw error;
      await openSigningWindow(params.login);
      return call(params);
    }
    if (result?.res_model !== SIGNING_CONFIRMATION) return result;
    return confirmStep(params.login, result.res_id, `${params.model}.${params.method}`);
  }

  // The portal answers a refused form with a redirect to the portal home or to a page with `error`.
  async function portalPost({ login, page, path, form = {} }) {
    const shown = await requestAs(login, page);
    const body = new URLSearchParams({ ...form, csrf_token: csrfToken(await shown.text(), page) });
    const response = await requestAs(login, path, { method: "POST", body });
    // An unread body leaves the connection half closed, which can crash the config process when Odoo ends it.
    await response.arrayBuffer();
    const location = new URL(response.headers.get("location") || path, baseUrl);
    if (response.status >= 400 || location.pathname === "/my" || location.searchParams.has("error")) {
      throw new Error(`${login}: posting ${path} was refused (${response.status} ${location.pathname}${location.search}).`);
    }
    return { status: response.status, location: location.pathname };
  }

  return {
    odooCall: callSigning,
    odooPortalPost: portalPost,
    odooForget: (login) => sessions.delete(login),
    ...settingsTasks(call),
  };
}

module.exports = { odooTasks };
