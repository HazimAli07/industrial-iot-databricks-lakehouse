from datetime import date
from pathlib import Path
import json
import tempfile
import unittest
from zipfile import ZipFile

import duckdb

from src.build_drive_study import ROOT, aggregate_day, daily_members, initialise


class DriveStudyTests(unittest.TestCase):
    def test_duplicate_grain_and_missing_temperature(self):
        with tempfile.TemporaryDirectory() as folder, duckdb.connect() as conn:
            initialise(conn)
            path = Path(folder) / "sample.csv"
            path.write_text(
                "date,serial_number,model,capacity_bytes,failure,smart_194_raw\n"
                "2025-07-01,A,X,10,0,32\n"
                "2025-07-01,A,X,10,0,32\n"
                "2025-07-01,B,X,10,1,111\n"
                "2025-07-01,C,X,10,0,28\n"
                "2025-07-01,C,X,10,1,28\n"
                "2025-07-02,D,X,10,0,30\n"
                "2025-07-01,E,X,0,0,30\n"
            )
            quality, models = aggregate_day(conn, path, date(2025, 7, 1), True)
            self.assertEqual(quality, {"raw": 7, "invalid": 2, "duplicates": 1, "conflicts": 2})
            self.assertEqual(models, [("X", 2, 1, 1, 32)])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM quarter_drives").fetchone(), (2,))

    def test_public_snapshot_reconciles(self):
        evidence = json.loads((ROOT / "docs/assets/quarter.json").read_text())
        meta = json.loads((ROOT / "reports/quality.json").read_text())
        self.assertEqual(evidence["files"], len(evidence["daily"]))
        self.assertEqual(evidence["files"], len(meta["dailyManifest"]))
        self.assertEqual(sum(row[1] for row in evidence["daily"]), evidence["driveDays"])
        self.assertEqual(sum(row[1] for row in evidence["models"]), evidence["driveDays"])
        self.assertEqual(sum(row[2] for row in evidence["models"]), evidence["failures"])
        self.assertEqual(sum(row[2] for row in evidence["daily"]), evidence["failures"])
        for name, series in evidence["series"].items():
            record = next(row for row in evidence["models"] if row[0] == name)
            self.assertEqual(sum(row[1] for row in series), record[1])
            self.assertEqual(sum(row[2] for row in series), record[2])

    def test_duplicate_partition_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.zip"
            with ZipFile(path, "w") as source:
                source.writestr("a/2025-07-01.csv", "")
                source.writestr("b/2025-07-01.csv", "")
            with ZipFile(path) as source, self.assertRaises(ValueError):
                daily_members(source)


if __name__ == "__main__":
    unittest.main()
