"""Whether two stored Office documents hold the same parts. The editing service writes a document again with new ZIP
timestamps when it saves once everyone has left, even when nothing in it changed since a save while editing."""

import tempfile
import zipfile

from odoo.addons.sol_laboratory.services import laboratory_bucket

# Bytes of a document kept in memory while it is read; a larger one is spooled to a temporary file.
SPOOL_BYTES = 16 * 1024 * 1024


def _parts(key):
    """The name, CRC-32 and size of each part of the stored document, from its ZIP directory."""
    with tempfile.SpooledTemporaryFile(SPOOL_BYTES) as spool:
        with laboratory_bucket.read(key) as chunks:
            for chunk in chunks:
                spool.write(chunk)
        spool.seek(0)
        with zipfile.ZipFile(spool) as archive:
            return {info.filename: (info.CRC, info.file_size) for info in archive.infolist()}


def same_parts(key, other_key):
    """True when the two stored documents have the same parts with the same contents. A document that is not a ZIP, or a
    bucket that cannot be read now, counts as different."""
    try:
        return _parts(key) == _parts(other_key)
    except (zipfile.BadZipFile, laboratory_bucket.BucketUnavailable):
        return False
