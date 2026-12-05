import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from tools import ent_package as ent


class EntryPackageTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "original.ent"
        self.tree = self.root / "entry"
        self.output = self.root / "repacked.ent"

    def write_archive(self, entries=(), project=b'{"objects":[]}', *, gzip_mode=True):
        def add(archive, name, kind, data):
            member = tarfile.TarInfo(name)
            member.type = kind
            if member.isfile():
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
            else:
                if member.islnk() or member.issym():
                    member.linkname = data
                archive.addfile(member)

        with tarfile.open(self.source, "w:gz" if gzip_mode else "w:") as archive:
            add(archive, "temp", tarfile.DIRTYPE, None)
            add(archive, ent.PROJECT, tarfile.REGTYPE, project)
            for entry in entries:
                add(archive, *entry)

    def test_round_trip_with_hardlink_and_empty_directory(self):
        self.write_archive([
            ("temp/empty", tarfile.DIRTYPE, None),
            ("temp/media", tarfile.REGTYPE, b"resource"),
            ("temp/shared", tarfile.LNKTYPE, "temp/media"),
        ])
        original = self.source.read_bytes()
        ent.unpack(self.source, self.tree)
        self.assertEqual((self.tree / "temp/media").stat().st_ino,
                         (self.tree / "temp/shared").stat().st_ino)
        ent.pack(self.tree, self.output)
        self.assertEqual(ent.read_archive(self.source)[0], ent.read_archive(self.output)[0])
        with tarfile.open(self.output) as archive:
            self.assertTrue(archive.getmember("temp/shared").islnk())
        self.assertEqual(self.source.read_bytes(), original)

    def test_rejects_unsafe_members_and_does_not_publish_partial_tree(self):
        for entry in (
            ("temp/../escape", tarfile.REGTYPE, b"bad"),
            ("/absolute", tarfile.REGTYPE, b"bad"),
            ("temp/PROJECT.JSON", tarfile.REGTYPE, b"duplicate"),
            ("temp/folder/file", tarfile.REGTYPE, b"missing parent"),
            ("temp/link", tarfile.SYMTYPE, "project.json"),
            ("temp/link", tarfile.LNKTYPE, "../outside"),
            ("temp/link", tarfile.LNKTYPE, "temp"),
            ("temp/link", tarfile.LNKTYPE, "temp/missing"),
            ("temp/pipe", tarfile.FIFOTYPE, None),
        ):
            with self.subTest(entry=entry):
                self.write_archive([entry])
                with self.assertRaises(ent.PackageError):
                    ent.unpack(self.source, self.tree)
                self.assertFalse(self.tree.exists())

    def test_rejects_corrupted_gzip_and_decompression_limit(self):
        self.write_archive()
        with patch.object(ent, "MAX_STREAM", 1024):
            with self.assertRaisesRegex(ent.PackageError, "size limit"):
                ent.read_archive(self.source)
        content = bytearray(self.source.read_bytes())
        content[-8] ^= 1
        self.source.write_bytes(content)
        with self.assertRaises(OSError):
            ent.read_archive(self.source)

    def test_pack_rejects_symlink_and_keeps_existing_output(self):
        self.write_archive()
        ent.unpack(self.source, self.tree)
        (self.tree / "temp/link").symlink_to(self.source)
        with self.assertRaises(ent.PackageError):
            ent.pack(self.tree, self.output)
        self.assertFalse(self.output.exists())
        self.output.write_bytes(b"existing")
        with self.assertRaises(ent.PackageError):
            ent.pack(self.tree, self.output)
        self.assertEqual(self.output.read_bytes(), b"existing")

    def test_validate_rejects_duplicate_json_keys(self):
        self.write_archive(project=b'{"objects":[],"objects":[]}')
        with self.assertRaisesRegex(ent.PackageError, "duplicate JSON key"):
            ent.validate(self.source)

    def test_validate_rejects_bad_resource_ids_paths_and_selected_picture(self):
        self.write_archive(project=b'''{"objects":[{
            "selectedPictureId":"other","sprite":{"pictures":[
            {"id":"pic","fileurl":"temp/ab/cd/image/a.png"},
            {"id":"pic","fileurl":"temp/ab/cd/image/b.png"}]}}]}''')
        with self.assertRaisesRegex(ent.PackageError, "4 resource integrity error"):
            with patch("sys.stderr", new_callable=io.StringIO):
                ent.validate(self.source)


if __name__ == "__main__":
    unittest.main()
