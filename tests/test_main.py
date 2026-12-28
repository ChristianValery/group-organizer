"""
Test suite for the upload endpoint in the 'backend/main.py' module.

To run this test suite, run the following command from the project root:
```
python -m unittest tests.test_main
```
"""


import asyncio
import datetime
import importlib
import io
import os
import tempfile
import unittest
from unittest import mock

import pandas as pd
from fastapi import HTTPException, UploadFile


class TestUpload(unittest.TestCase):
    """
    Test suite for the upload endpoint, run from an empty directory.
    """

    @classmethod
    def setUpClass(cls):
        # The application creates its database in the current directory.
        cls.directory = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        cls.addClassCleanup(cls.directory.cleanup)
        cls.addClassCleanup(os.chdir, os.getcwd())
        os.chdir(cls.directory.name)
        patcher = mock.patch.object(tempfile, "tempdir", cls.directory.name)
        patcher.start()
        cls.addClassCleanup(patcher.stop)
        cls.main = importlib.import_module("backend.main")
        cls.addClassCleanup(cls.main.engine.dispose)

    def _upload(self, contents: bytes, table_capacity: int = 4) -> dict:
        file = UploadFile(io.BytesIO(contents), filename="people.xlsx")
        return asyncio.run(self.main.upload_excel(table_capacity, file))

    def _workbook(self, names, compatible=(), incompatible=()) -> bytes:
        columns = {"name": names, "compatible": compatible, "incompatible": incompatible}
        df = pd.DataFrame({key: pd.Series(list(value), dtype=object)
                           for key, value in columns.items()})
        buffer = io.BytesIO()
        df.to_excel(buffer, index=False)
        return buffer.getvalue()

    def test_database_directory_is_created(self):
        """Test that the application starts without an existing database directory."""
        self.assertTrue(os.path.exists(os.path.join("database", "seating.db")))

    def test_extra_table_is_used(self):
        """Test that the saved plan has more tables when constraints require it."""
        result = self._upload(self._workbook(
            ["Alice", "Bob", "Charlie", "David"], incompatible=["Alice/Bob"]))
        self.assertTrue(result["status"], result)
        db = self.main.SessionLocal()
        plan = db.get(self.main.SeatingSession, result["session_id"]).seating_plan
        db.close()
        self.assertEqual(len(plan), 2)

    def test_names_with_spaces(self):
        """Test that spaces around names do not break the upload."""
        result = self._upload(self._workbook(["Alice ", "Bob"], ["Alice: Bob"]))
        self.assertTrue(result["status"], result)

    def test_unreadable_file(self):
        """Test that a file that is not a workbook is refused without an exception."""
        self.assertFalse(self._upload(b"not a workbook")["status"])

    def test_capacity_has_a_minimum(self):
        """Test that the API declares 1 as the minimum table capacity."""
        parameters = self.main.app.openapi()["paths"]["/upload/"]["post"]["parameters"]
        capacity = next(p for p in parameters if p["name"] == "table_capacity")
        self.assertEqual(capacity["schema"]["minimum"], 1)

    def test_uploaded_file_is_not_stored(self):
        """Test that only the plan is saved, and nothing when there is no plan."""
        columns = set(self.main.SeatingSession.__table__.columns.keys())
        self.assertEqual(columns, {"session_id", "seating_plan", "create_at"})
        db = self.main.SessionLocal()
        self.addCleanup(db.close)
        before = db.query(self.main.SeatingSession).count()
        result = self._upload(self._workbook(
            ["Alice", "Bob"], ["Alice:Bob"], ["Alice/Bob"]))
        self.assertFalse(result["status"])
        self.assertEqual(db.query(self.main.SeatingSession).count(), before)

    def test_no_temporary_file_is_left(self):
        """Test that the temporary copy is deleted, whether the upload works or not."""
        for contents in (self._workbook(["Alice", "Bob"]), b"not a workbook",
                         b"PK\x03\x04 truncated"):
            with self.subTest(contents=contents[:20]):
                self._upload(contents)
                left = [name for name in os.listdir(self.directory.name)
                        if name.endswith(".xlsx")]
                self.assertEqual(left, [])

    def _create_plan(self, age: datetime.timedelta = datetime.timedelta()) -> str:
        """Uploads a valid file, and makes the saved plan as old as requested."""
        session_id = self._upload(self._workbook(["Alice", "Bob"]))["session_id"]
        db = self.main.SessionLocal()
        db.get(self.main.SeatingSession, session_id).create_at -= age
        db.commit()
        db.close()
        return session_id

    def _saved_ids(self) -> set:
        db = self.main.SessionLocal()
        ids = {row.session_id for row in db.query(self.main.SeatingSession)}
        db.close()
        return ids

    def test_download_leaves_no_file(self):
        """Test that the plan is downloaded without a copy on the disk."""
        session_id = self._create_plan()
        response = asyncio.run(self.main.download_seating(session_id))
        plan = pd.read_excel(io.BytesIO(response.body))
        self.assertCountEqual(plan["Table_1"].dropna(), ["Alice", "Bob"])
        self.assertEqual(os.listdir(self.directory.name), ["database"])

    def test_plan_expires_after_24_hours(self):
        """Test that a plan can be downloaded for 24 hours, but not longer."""
        recent = self._create_plan(datetime.timedelta(hours=23, minutes=55))
        expired = self._create_plan(datetime.timedelta(hours=24, minutes=5))
        self.assertEqual(
            asyncio.run(self.main.download_seating(recent)).status_code, 200)
        with self.assertRaises(HTTPException) as error:
            asyncio.run(self.main.download_seating(expired))
        self.assertEqual(error.exception.status_code, 404)

    def test_upload_deletes_expired_plans(self):
        """Test that an upload deletes the expired plans and keeps the others."""
        recent = self._create_plan()
        expired = self._create_plan(datetime.timedelta(hours=25))
        self._upload(b"not a workbook")
        self.assertIn(recent, self._saved_ids())
        self.assertNotIn(expired, self._saved_ids())

    def test_delete_removes_the_plan(self):
        """Test that the delete endpoint removes the plan from the database."""
        session_id = self._create_plan()
        asyncio.run(self.main.delete_seating_plan(session_id))
        self.assertNotIn(session_id, self._saved_ids())
        with self.assertRaises(HTTPException) as error:
            asyncio.run(self.main.delete_seating_plan(session_id))
        self.assertEqual(error.exception.status_code, 404)


if __name__ == '__main__':
    unittest.main()
