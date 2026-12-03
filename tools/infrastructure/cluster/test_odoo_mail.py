"""The Brevo secret and sender of the Odoo that Argo CD deploys from infra/cluster."""

import unittest

from test_ingress_routes import render

ODOO = "infra/cluster/onlyoffice-demo-odoo"
BREVO_KEYS = {
    "BREVO_SMTP_HOST",
    "BREVO_SMTP_PORT",
    "BREVO_SMTP_USER",
    "BREVO_SMTP_PASSWORD",
    "BREVO_WEBHOOK_TOKEN",
    "BREVO_ALLOWED_RECIPIENTS",
}


def find(resources, kind, name):
    return next(resource for resource in resources if resource["kind"] == kind and resource["metadata"]["name"] == name)


def brevo_references(container):
    return [source for source in container.get("envFrom", []) if source.get("secretRef", {}).get("name") == "brevo"]


class TestOdooMail(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = render(ODOO)

    def test_the_brevo_secret_reads_its_keys_from_doppler(self):
        secret = find(self.resources, "ExternalSecret", "brevo")
        self.assertEqual(secret["spec"]["secretStoreRef"]["name"], "doppler")
        self.assertEqual({item["remoteRef"]["key"] for item in secret["spec"]["data"]}, BREVO_KEYS)
        self.assertEqual({item["secretKey"] for item in secret["spec"]["data"]}, BREVO_KEYS)

    def test_only_the_odoo_container_gets_brevo_and_starts_without_it(self):
        containers = find(self.resources, "Deployment", "odoo")["spec"]["template"]["spec"]["containers"]
        for container in containers:
            with self.subTest(container=container["name"]):
                references = brevo_references(container)
                if container["name"] == "odoo":
                    self.assertEqual(len(references), 1)
                    self.assertIs(references[0]["secretRef"].get("optional"), True)
                else:
                    self.assertEqual(references, [])
        upgrade = find(self.resources, "Job", "odoo-upgrade")
        for container in upgrade["spec"]["template"]["spec"]["containers"]:
            self.assertEqual(brevo_references(container), [])

    def test_odoo_sends_from_the_domain_brevo_authenticates(self):
        config = find(self.resources, "ExternalSecret", "odoo-config")
        conf = config["spec"]["target"]["template"]["data"]["odoo.conf"]
        self.assertIn("email_from = Medilab <no-reply@notify.soltunemontepre.tech>", conf)
        self.assertIn("from_filter = notify.soltunemontepre.tech", conf)
        self.assertIn("smtp_server = mailpit", conf)


if __name__ == "__main__":
    unittest.main()
