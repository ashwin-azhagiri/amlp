import sqlite3
import sys
import unittest
from pathlib import Path

for _folder in ("data_build", "training", "webapp/server"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / _folder))
from database_views import protect_raw_tables


class RawImmutabilityTest(unittest.TestCase):
    def test_update_delete_and_replace_cannot_rewrite_raw_rows(self):
        conn = sqlite3.connect(":memory:")
        conn.executescript("""
          CREATE TABLE meta_raw_tables(table_name TEXT);
          INSERT INTO meta_raw_tables VALUES ('raw_example');
          CREATE TABLE raw_example(_raw_source_id TEXT,_raw_row_number INTEGER,value TEXT,
                                   PRIMARY KEY(_raw_source_id,_raw_row_number));
          INSERT INTO raw_example VALUES ('source1',2,'original');
        """)
        protect_raw_tables(conn)
        self.assertEqual(conn.execute("PRAGMA recursive_triggers").fetchone()[0], 0)
        for statement in ["UPDATE raw_example SET value='changed'", "DELETE FROM raw_example",
                          "INSERT OR REPLACE INTO raw_example VALUES ('source1',2,'changed')"]:
            with self.assertRaises(sqlite3.IntegrityError):
                conn.execute(statement)
            self.assertEqual(conn.execute("SELECT value FROM raw_example").fetchall(), [("original",)])
        conn.execute("INSERT INTO raw_example VALUES ('source2',2,'new snapshot')")
        self.assertEqual(conn.execute("SELECT count(*) FROM raw_example").fetchone()[0], 2)
        conn.close()


if __name__ == "__main__":
    unittest.main()
