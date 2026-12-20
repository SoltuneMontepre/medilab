from odoo.tests import HttpCase, tagged

from .people_case import PeopleCase
from odoo.addons.sol_laboratory.constants.models import MODEL_DOCUMENT_LOCK, MODEL_REGULATION

PASSWORD = "document-lock-pass-1"


@tagged("post_install", "-at_install")
class TestDocumentLockSignOut(HttpCase, PeopleCase):
    """The chemist edits a regulation and signs out without saving; the microbiologist needs it next."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.grant(cls.chemist, "regulation.edit.all")
        cls.grant(cls.microbiologist, "regulation.edit.all")
        cls.chemist.user_id.password = PASSWORD
        cls.regulation = cls.env[MODEL_REGULATION].create({"code": "QCVN 01-1:2018/BYT", "name": "Drinking water"})

    def lock(self):
        return self.env[MODEL_DOCUMENT_LOCK].search(
            [("document_model", "=", MODEL_REGULATION), ("document_id", "=", self.regulation.id)], limit=1
        )

    def start_editing(self):
        self.authenticate(self.chemist.user_id.login, PASSWORD)
        self.assertEqual(self.as_person(self.regulation, self.chemist).lock_take(), {"taken": True})

    def assert_free_for_the_next_user(self):
        self.env.invalidate_all()
        self.assertEqual((self.lock().status, self.lock().release_reason), ("released", "left"))
        other = self.as_person(self.regulation, self.microbiologist)
        self.assertFalse(other.lock_message)
        self.assertEqual(other.lock_take(), {"taken": True})

    def test_signing_out_releases_the_editing_lock(self):
        self.start_editing()

        response = self.url_open("/web/session/logout", data={"csrf_token": self.csrf_token()}, allow_redirects=False)

        self.assertEqual(response.status_code, 303)
        self.assert_free_for_the_next_user()

    def test_ending_the_session_releases_the_editing_lock(self):
        self.start_editing()

        response = self.url_open("/web/session/destroy", json=self.build_rpc_payload())

        self.assertNotIn("error", response.json())
        self.assert_free_for_the_next_user()

    def test_signing_out_keeps_the_lock_of_another_user(self):
        self.assertEqual(self.as_person(self.regulation, self.microbiologist).lock_take(), {"taken": True})
        self.authenticate(self.chemist.user_id.login, PASSWORD)

        self.url_open("/web/session/logout", data={"csrf_token": self.csrf_token()}, allow_redirects=False)

        self.env.invalidate_all()
        self.assertEqual(self.lock().status, "active")
