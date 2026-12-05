"""Safety checks for the literal core-test Task entrypoint."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import core_test_guard
from core_test_guard import CoreTestError, _database_names, _run_directory, prepare


class CoreTestGuardTest(unittest.TestCase):
    def test_app_database_is_never_a_test_database(self):
        with self.assertRaisesRegex(CoreTestError, "application database"):
            _database_names("medilab", "medilab", "1 2")

    def test_app_database_cannot_match_a_shard_database(self):
        with self.assertRaisesRegex(CoreTestError, "application database"):
            _database_names("medilab_test", "medilab_test_1", "1 2")

    def test_test_database_and_shards_are_validated_before_compose(self):
        for database, shards in (
            ("medilab_test;dropdb", "1 2"),
            ("medilab_test", "1;2"),
            ("medilab_test", "1 1"),
        ):
            with (
                self.subTest(database=database, shards=shards),
                self.assertRaises(CoreTestError),
            ):
                _database_names(database, "medilab", shards)

    def test_run_directory_is_derived_from_validated_database(self):
        self.assertEqual(
            _run_directory("medilab_test"), "/var/lib/odoo/medilab_test-run"
        )

    def test_preflight_refuses_existing_database_without_cleanup(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("core_test_guard.MARKERS", Path(directory)),
            patch.dict(
                os.environ,
                {
                    "TEST_DB": "medilab_test",
                    "TEST_RUN_DIR": "/var/lib/odoo/medilab_test-run",
                    "SHARD_NUMBERS": "1 2",
                },
            ),
            patch(
                "core_test_guard._resolve",
                return_value=("medilab-test", None, [], {"MEDILAB_DB_NAME": "medilab"}),
            ),
            patch("core_test_guard._database_exists", return_value=True),
            patch("core_test_guard._compose") as compose,
            self.assertRaisesRegex(CoreTestError, "already exists"),
        ):
            prepare()
        compose.assert_not_called()


class InstalledCopyTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.markers = self.root / ".local/core-test-runs"
        self.markers.mkdir(parents=True)
        module = self.root / "src/core/modules/sol_x"
        (module / "models").mkdir(parents=True)
        (module / "tests").mkdir()
        (module / "models/thing.py").write_text("a = 1\n", encoding="utf-8")
        (module / "tests/test_thing.py").write_text("b = 1\n", encoding="utf-8")
        environment = {
            "TEST_DB": "medilab_test",
            "TEST_RUN_DIR": "/var/lib/odoo/medilab_test-run",
            "SHARD_NUMBERS": "1",
            "MODULES": "sol_x",
        }
        for patcher in (
            patch("core_test_guard.ROOT", self.root),
            patch("core_test_guard.MODULES_DIR", self.root / "src/core/modules"),
            patch("core_test_guard.INSTALL_INPUTS", ()),
            patch("core_test_guard.MARKERS", self.markers),
            patch.dict(os.environ, environment),
            patch(
                "core_test_guard._resolve",
                return_value=("medilab-test", None, [], {"MEDILAB_DB_NAME": "medilab"}),
            ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.compose = patch("core_test_guard._compose").start()
        self.addCleanup(patch.stopall)
        self.compose.return_value.returncode = 0
        _context, path, state = core_test_guard._selection()
        path.write_text(
            json.dumps({**state, "names": list(state["names"])}), encoding="utf-8"
        )
        self.copy_marker = self.markers / "medilab-test-medilab_test-cache.json"

    def commands(self):
        return [call.args[1:] for call in self.compose.call_args_list]

    def test_a_change_in_tests_keeps_the_key_and_a_change_in_a_model_does_not(self):
        key = core_test_guard.install_key("sol_x")
        module = self.root / "src/core/modules/sol_x"
        (module / "tests/test_thing.py").write_text("b = 2\n", encoding="utf-8")
        self.assertEqual(core_test_guard.install_key("sol_x"), key)
        (module / "models/thing.py").write_text("a = 2\n", encoding="utf-8")
        self.assertNotEqual(core_test_guard.install_key("sol_x"), key)

    def test_a_file_outside_the_installed_modules_keeps_the_key(self):
        key = core_test_guard.install_key("sol_x")
        modules = self.root / "src/core/modules"
        (modules / "coverage.xml").write_text("<coverage/>", encoding="utf-8")
        (modules / "sol_other").mkdir()
        (modules / "sol_other/thing.py").write_text("c = 1", encoding="utf-8")
        self.assertEqual(core_test_guard.install_key("sol_x"), key)

    def test_other_modules_have_another_key(self):
        self.assertNotEqual(
            core_test_guard.install_key("sol_x"),
            core_test_guard.install_key("sol_x,sol_y"),
        )

    def test_restore_without_a_copy_asks_for_an_install(self):
        with (
            patch("core_test_guard._database_exists", return_value=False),
            self.assertRaises(SystemExit) as stopped,
        ):
            core_test_guard.restore()
        self.assertEqual(stopped.exception.code, core_test_guard.NO_COPY)
        self.compose.assert_not_called()

    def test_a_copy_database_without_its_marker_is_never_removed(self):
        with (
            patch("core_test_guard._database_exists", return_value=True),
            self.assertRaisesRegex(CoreTestError, "without a marker"),
        ):
            core_test_guard.restore()
        self.compose.assert_not_called()

    def test_save_then_restore_copies_the_database_and_the_filestore(self):
        with patch("core_test_guard._database_exists", return_value=False):
            core_test_guard.save()
        self.assertIn(
            ("exec", "-T", "postgres", "createdb", "-U", "root", "-T", "medilab_test", "medilab_test_cache"),
            self.commands(),
        )  # fmt: skip
        self.assertTrue(self.copy_marker.exists())
        self.compose.reset_mock()
        with patch("core_test_guard._database_exists", return_value=True):
            core_test_guard.restore()
        self.assertEqual(
            self.commands()[0],
            ("exec", "-T", "postgres", "createdb", "-U", "root", "-T", "medilab_test_cache", "medilab_test"),
        )  # fmt: skip
        self.assertIn("/var/lib/odoo/medilab_test-cache", self.commands()[1])

    def test_a_copy_of_older_sources_is_removed_and_an_install_is_asked_for(self):
        with patch("core_test_guard._database_exists", return_value=False):
            core_test_guard.save()
        self.compose.reset_mock()
        model = self.root / "src/core/modules/sol_x/models/thing.py"
        model.write_text("a = 2\n", encoding="utf-8")
        with (
            patch("core_test_guard._database_exists", return_value=True),
            self.assertRaises(SystemExit) as stopped,
        ):
            core_test_guard.restore()
        self.assertEqual(stopped.exception.code, core_test_guard.NO_COPY)
        self.assertIn(
            ("exec", "-T", "postgres", "dropdb", "-U", "root", "--if-exists", "medilab_test_cache"),
            self.commands(),
        )  # fmt: skip
        self.assertFalse(self.copy_marker.exists())

    def test_a_copy_of_another_checkout_is_refused(self):
        with patch("core_test_guard._database_exists", return_value=False):
            core_test_guard.save()
        saved = json.loads(self.copy_marker.read_text(encoding="utf-8"))
        self.copy_marker.write_text(
            json.dumps({**saved, "worktree": "elsewhere"}), encoding="utf-8"
        )
        self.compose.reset_mock()
        with (
            patch("core_test_guard._database_exists", return_value=True),
            self.assertRaisesRegex(CoreTestError, "another Compose selection"),
        ):
            core_test_guard.restore()
        self.compose.assert_not_called()


if __name__ == "__main__":
    unittest.main()
