import io

from lxml import etree

from odoo.exceptions import AccessError
from odoo.fields import Command
from odoo.tests import new_test_user, tagged

from .assertions import assert_instance
from .request_case import RequestCase
from odoo.addons.sol_laboratory.constants.models import MODEL_SAMPLE
from odoo.addons.sol_laboratory.constants.xml_ids import TEST_REQUEST_READER_GROUP
from odoo.addons.sol_laboratory.services.record_id import persisted_id

PHOTO = b"\x89PNG\r\n\x1a\nphoto"


@tagged("post_install", "-at_install")
class TestSamplePhoto(RequestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        reader = "sol_laboratory.group_permission_{}_read_all"
        cls.tester = new_test_user(cls.env, login="photo.tester", groups=f"base.group_user,{reader.format('sample')}")
        cls.reader = new_test_user(
            cls.env,
            login="photo.reader",
            groups=f"base.group_user,{reader.format('sample')},{TEST_REQUEST_READER_GROUP}",
        )
        cls.delivery = new_test_user(
            cls.env,
            login="photo.delivery",
            groups=(
                f"base.group_user,{reader.format('sample')},{TEST_REQUEST_READER_GROUP},"
                "sol_laboratory.group_permission_sample_create_all,"
                "sol_laboratory.group_permission_sample_handover_create_all"
            ),
        )

    def test_a_photo_from_the_mobile_app_appears_on_the_sample(self):
        photo = self.sample.action_attach_photo(b"\x89PNG\r\n\x1a\nphoto", "collected.png")

        self.assertEqual(self.sample.with_user(self.reader).photo_ids, photo)
        self.assertEqual((photo.res_model, photo.res_id), (MODEL_SAMPLE, self.sample.id))

    def test_a_sample_photo_is_readable_by_a_test_request_reader_and_not_by_a_tester(self):
        photo = self.env["ir.attachment"].create(
            {
                "name": "bottle.jpg",
                "raw": b"photo",
                "mimetype": "image/jpeg",
                "res_model": MODEL_SAMPLE,
                "res_id": self.sample.id,
            }
        )

        self.assertEqual(photo.with_user(self.reader).name, "bottle.jpg")
        with self.assertRaises(AccessError):
            photo.with_user(self.tester).read(["name"])
        self.assertFalse(self.env["ir.attachment"].with_user(self.tester).search([("id", "=", photo.id)]))

    def test_delivery_can_attach_a_collection_photo_without_editing_the_photo_relation(self):
        sample = self.sample.with_user(self.delivery)
        photo = sample.action_attach_photo(b"\x89PNG\r\n\x1a\nphoto", "collected.png")

        self.assertEqual(sample.photo_ids, photo)
        self.assertEqual((photo.res_model, photo.res_id), (MODEL_SAMPLE, sample.id))
        with self.assertRaises(AccessError):
            sample.write({"photo_ids": [Command.unlink(persisted_id(photo))]})
        self.assertEqual(sample.photo_ids, photo)

    def test_collection_photo_permission_ends_after_reception(self):
        self.sample.status = "testing"
        with self.assertRaises(AccessError):
            self.sample.with_user(self.delivery).action_attach_photo(b"\x89PNG\r\n\x1a\nphoto", "testing.png")

        self.assertFalse(self.sample.photo_ids)

    def upload(self, sample, name="received.png"):
        """The photo the user uploads to the sample from its form, as the web client's upload route does."""
        return (
            self.env["ir.attachment"]
            .with_user(sample.env.user)
            ._upload_file(
                io.BytesIO(PHOTO),
                {"name": name, "mimetype": "image/png", "res_model": MODEL_SAMPLE, "res_id": sample.id},
            )
        )

    def photo_field(self, user):
        arch = etree.fromstring(self.env[MODEL_SAMPLE].with_user(user).get_view(view_type="form")["arch"])
        return arch.find(".//field[@name='photo_ids']")

    def test_delivery_attaches_a_photo_on_the_web_to_a_received_sample(self):
        self.sample.status = "received"
        sample = self.sample.with_user(self.delivery)

        self.assertTrue(sample.lock_take()["taken"])
        photo = self.upload(sample)
        sample.write({"photo_ids": [Command.link(persisted_id(photo))]})

        self.assertEqual(sample.photo_ids, photo)
        self.assertEqual((photo.res_model, photo.res_id), (MODEL_SAMPLE, sample.id))

    def test_delivery_attaches_a_photo_with_the_intake_of_an_expected_sample(self):
        sample = self.sample.with_user(self.delivery)

        photo = self.upload(sample, "collected.png")
        sample.write(
            {
                "received_count": 1,
                "packaging_type_id": self.env.ref("sol_laboratory.packaging_type_bottle").id,
                "photo_ids": [Command.link(persisted_id(photo))],
            }
        )

        self.assertEqual(sample.photo_ids, photo)
        self.assertEqual(self.sample.received_count, 1)

    def test_delivery_cannot_upload_a_photo_once_the_sample_is_tested(self):
        self.sample.status = "testing"
        with self.assertRaises(AccessError):
            self.upload(self.sample.with_user(self.delivery))

    def test_delivery_links_only_photos_they_uploaded_to_the_sample(self):
        other = self.create_request().sample_ids.with_user(self.delivery)
        theirs = self.upload(other)
        document = self.env["ir.attachment"].create(
            {"name": "contract.pdf", "raw": b"%PDF", "res_model": MODEL_SAMPLE, "res_id": self.sample.id}
        )

        for attachment in (theirs, document):
            with self.subTest(attachment=attachment.name), self.assertRaises(AccessError):
                self.sample.with_user(self.delivery).write({"photo_ids": [Command.link(persisted_id(attachment))]})
        self.assertFalse(self.sample.photo_ids)
        self.assertEqual((theirs.res_model, theirs.res_id), (MODEL_SAMPLE, other.id))

    def test_delivery_may_add_photos_on_the_form_until_the_sample_is_tested(self):
        field = assert_instance(self.photo_field(self.delivery), etree._Element)

        self.assertEqual(field.get("readonly"), "status not in ('expected', 'collecting', 'on_hold', 'received')")
        self.assertIsNone(self.photo_field(self.tester))
