from odoo.tests import HttpCase

PASSWORD = "json-rpc-case-pass-1"
CALL_KW = "/web/dataset/call_kw"


class JsonRpcCase(HttpCase):
    """Model methods called over HTTP as the web client calls them, through the JSON-RPC route of the back office."""

    def sign_in(self, user):
        user.sudo().password = PASSWORD
        self.authenticate(user.login, PASSWORD)

    def json_rpc(self, model, method, args, kwargs=None):
        """The server's JSON-RPC answer to a model method called in the signed-in session."""
        params = {"model": model, "method": method, "args": args, "kwargs": kwargs or {}}
        response = self.url_open(
            f"{CALL_KW}/{model}/{method}",
            json={"jsonrpc": "2.0", "method": "call", "params": params},
        )
        self.assertEqual(response.status_code, 200)
        self.env.invalidate_all()
        return response.json()

    def call(self, model, method, args, kwargs=None):
        """The result of a call the server must accept."""
        answer = self.json_rpc(model, method, args, kwargs)
        self.assertNotIn("error", answer, f"{model}.{method} was refused.")
        return answer.get("result")

    def refusal(self, model, method, args, kwargs=None):
        """The exception class and the message of a call the server must refuse."""
        answer = self.json_rpc(model, method, args, kwargs)
        self.assertIn("error", answer, f"{model}.{method} was not refused.")
        data = answer["error"]["data"]
        return data["name"], data["message"]
