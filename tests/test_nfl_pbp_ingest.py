import csv
import gzip
import io
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from nfl_pbp_ingest import REQUIRED, historical_rows, ingest

def fixture(days):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=sorted(REQUIRED))
    writer.writeheader()
    for i, day in enumerate(days):
        writer.writerow(dict(game_id="2025_01_KC_LA", play_id=i+1,
                             game_date=day, season=2025, play_type="pass"))
    return buf.getvalue()

class IngestTest(unittest.TestCase):
    def test_strict_cutoff(self):
        rows = csv.DictReader(io.StringIO(fixture(["2025-09-01", "2025-09-02", "2025-09-03"])))
        result = list(historical_rows(rows, date(2025,9,2), 2025))
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["play_id"], "1")

    def test_missing_columns(self):
        with self.assertRaises(ValueError):
            list(historical_rows(csv.DictReader(io.StringIO("game_id\nx\n")), date(2026,1,1), 2025))

    def test_duplicate_keys(self):
        data = fixture(["2025-09-01"])
        with self.assertRaises(ValueError):
            list(historical_rows(csv.DictReader(io.StringIO(data + data.splitlines()[1] + "\n")), date(2026,1,1), 2025))

    def test_ingest(self):
        with tempfile.TemporaryDirectory() as tmp:
            source, dest = Path(tmp)/"raw.gz", Path(tmp)/"clean.gz"
            with gzip.open(source, "wt") as f:
                f.write(fixture(["2025-09-01", "2025-09-02"]))
            meta = ingest(source, dest, date(2025,9,2), 2025)
            self.assertEqual(meta["plays"], 1)
            self.assertEqual(meta["games"], 1)
            with gzip.open(dest, "rt") as f:
                self.assertEqual(len(list(csv.DictReader(f))), 1)
            with self.assertRaises(ValueError):
                ingest(source, dest, date(2025,9,1), 2025)
