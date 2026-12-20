"""Order of the Traefik routes of every IngressRoute that Argo CD deploys from infra/cluster."""

import re
import subprocess
import unittest
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
APPLICATIONS = ROOT / "infra/cluster/applications"
REPOSITORY = "https://github.com/SoltuneMontepre/medilab.git"
HOST = re.compile(r"Host\(`([^`]+)`\)")
# A path matcher that is not negated narrows a route; a route of a host without one is its catch-all.
PATH_MATCHER = re.compile(r"(?<!!)\b(?:Path|PathPrefix|PathRegexp)\(")


def render(path):
    result = subprocess.run(
        ["kubectl", "kustomize", str(ROOT / path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return [resource for resource in yaml.safe_load_all(result.stdout) if resource]


def ingress_routes(node):
    """Yield every IngressRoute inside a resource, such as one in a chart's values."""
    if isinstance(node, dict):
        if node.get("kind") == "IngressRoute":
            yield node
            return
        for value in node.values():
            yield from ingress_routes(value)
    elif isinstance(node, list):
        for value in node:
            yield from ingress_routes(value)


def deployed_routes():
    """Return (application, IngressRoute, entry point, route) for every route Argo CD deploys."""
    routes = []
    for manifest in sorted(APPLICATIONS.glob("*.yaml")):
        application = yaml.safe_load(manifest.read_text(encoding="utf-8"))
        spec = application["spec"]
        resources = [application]
        for source in spec.get("sources") or [spec["source"]]:
            if source.get("repoURL") == REPOSITORY and "path" in source:
                resources += render(source["path"])
        for resource in resources:
            for ingress in ingress_routes(resource):
                for entry_point in ingress["spec"]["entryPoints"]:
                    routes += [
                        (
                            application["metadata"]["name"],
                            ingress["metadata"]["name"],
                            entry_point,
                            route,
                        )
                        for route in ingress["spec"]["routes"]
                    ]
    return routes


def priority(route):
    """Traefik ranks a route by its priority, or by the length of its rule when it sets none."""
    return route.get("priority") or len(route["match"])


class TestIngressRoutes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routes = deployed_routes()
        cls.hosts = defaultdict(list)
        for application, ingress, entry_point, route in cls.routes:
            for host in HOST.findall(route["match"]):
                cls.hosts[entry_point, host].append((application, ingress, route))

    def test_odoo_sends_the_websocket_to_its_websocket_port_on_each_host(self):
        odoo_hosts = {
            host
            for (entry_point, host), routes in self.hosts.items()
            if entry_point == "web"
            and any(application == "odoo" for application, _ingress, _route in routes)
        }
        self.assertTrue(odoo_hosts)
        for host in odoo_hosts:
            with self.subTest(host=host):
                websocket = [
                    route
                    for application, _ingress, route in self.hosts["web", host]
                    if application == "odoo"
                    and "PathPrefix(`/websocket`)" in route["match"]
                ]
                self.assertEqual(len(websocket), 1)
                self.assertEqual(
                    [service["port"] for service in websocket[0]["services"]],
                    ["websocket"],
                )

    def test_routes_sharing_a_host_set_their_priority(self):
        for (entry_point, host), routes in self.hosts.items():
            if len(routes) < 2:
                continue
            for application, ingress, route in routes:
                with self.subTest(
                    application=application,
                    ingress=ingress,
                    entry_point=entry_point,
                    host=host,
                ):
                    self.assertIn("priority", route, route["match"])

    def test_every_path_route_outranks_the_catch_all_of_its_host(self):
        for (entry_point, host), routes in self.hosts.items():
            catch_alls = [
                route
                for _application, _ingress, route in routes
                if not PATH_MATCHER.search(route["match"])
            ]
            self.assertLessEqual(len(catch_alls), 1, f"{entry_point} {host}")
            for application, ingress, route in routes:
                if not catch_alls or route is catch_alls[0]:
                    continue
                with self.subTest(
                    application=application,
                    ingress=ingress,
                    entry_point=entry_point,
                    match=route["match"],
                ):
                    self.assertGreater(priority(route), priority(catch_alls[0]))


if __name__ == "__main__":
    unittest.main()
