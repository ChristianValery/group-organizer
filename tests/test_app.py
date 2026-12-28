"""
Test suite for the Streamlit interface in the 'frontend/app.py' module.
The backend is replaced by a mock, so no server is needed.

To run this test suite, run the following command from the project root:
```
python -m unittest tests.test_app
```
"""


import io
import os
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd
from streamlit.testing.v1 import AppTest

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"


def _workbook(columns: dict) -> bytes:
    buffer = io.BytesIO()
    pd.DataFrame(columns).to_excel(buffer, index=False)
    return buffer.getvalue()


VALID_FILE = _workbook(
    {"name": ["Alice", "Bob"], "compatible": ["Alice:Bob", None], "incompatible": [None, None]})


class TestApp(unittest.TestCase):
    """
    Test suite for the generation of a seating plan in the interface.
    """

    def setUp(self):
        # The application reads its template relatively to the frontend directory.
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(FRONTEND)
        plan = mock.Mock(status_code=200, content=_workbook({"Table_1": ["Alice", "Bob"]}))
        upload = mock.Mock(status_code=200)
        upload.json.return_value = {"status": True, "session_id": "test"}
        self.post = self._patch("requests.post", return_value=upload)
        self._patch("requests.get", return_value=plan)
        self.uploader = self._patch("streamlit.file_uploader")
        self.app = AppTest.from_file(str(FRONTEND / "app.py"), default_timeout=30).run()

    def _patch(self, target: str, **kwargs) -> mock.Mock:
        patcher = mock.patch(target, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def _generate(self, contents: bytes) -> None:
        self.uploader.side_effect = lambda *args, **kwargs: io.BytesIO(contents)
        self.app.sidebar.selectbox[0].select("Seating Arrangement Tool").run()
        self.app.button(key="generateBtn").click().run()

    def _assert_refused(self) -> None:
        self.assertEqual(len(self.app.exception), 0, self.app.exception)
        self.assertEqual(len(self.app.error), 1)
        self.assertEqual(len(self.app.success), 0)

    def test_valid_file(self):
        """Test that a valid file produces a plan."""
        self._generate(VALID_FILE)
        self.assertEqual(len(self.app.exception), 0, self.app.exception)
        self.assertEqual(len(self.app.error), 0)
        self.assertEqual(len(self.app.dataframe), 2)

    def test_unreadable_file(self):
        """Test that a file that is not a workbook is refused with a message."""
        for contents in (b"not a workbook", b"PK\x03\x04 truncated"):
            with self.subTest(contents=contents):
                self.post.reset_mock()
                self._generate(contents)
                self._assert_refused()
                self.post.assert_not_called()

    def test_missing_column(self):
        """Test that a file without the expected columns is refused with a message."""
        self._generate(_workbook({"Name": ["Alice", "Bob"]}))
        self._assert_refused()
        self.post.assert_not_called()

    def test_previous_plan_is_cleared(self):
        """Test that the previous plan disappears when a new generation fails."""
        self._generate(VALID_FILE)
        self._generate(b"not a workbook")
        self._assert_refused()
        self.app.run()
        self.assertEqual(len(self.app.success), 0)


if __name__ == '__main__':
    unittest.main()
