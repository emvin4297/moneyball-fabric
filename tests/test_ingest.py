import gzip
from pathlib import Path

import pandas as pd

from moneyball_fabric.config import EXTENDED_BRONZE_TABLES
from moneyball_fabric.ingest import (
    IngestMeta,
    bronze_table_present,
    missing_bronze_tables,
    read_csv_gz_bytes,
    table_url,
)


class _Response:
    def __init__(self, content: bytes):
        self.status_code = 200
        self.headers = {
            "ETag": '"abc123"',
            "Last-Modified": "Sat, 05 Sep 2026 09:12:02 GMT",
            "Content-Length": str(len(content)),
        }
        self.content = content

    def raise_for_status(self) -> None:
        return None

    def close(self) -> None:
        return None


def test_table_url_and_metadata_shape():
    url = table_url("players")
    assert url.endswith("players.csv.gz")
    meta = IngestMeta(
        table_name="players",
        source_url=url,
        etag='"abc"',
        last_modified="Sat, 05 Sep 2026 09:12:02 GMT",
        content_length=10,
        row_count=3,
        snapshot_cutoff="summer-2026-freeze",
        ingested_at="2026-12-02T00:00:00+00:00",
        status_code=200,
    )
    assert meta.row_count == 3
    assert meta.snapshot_cutoff == "summer-2026-freeze"


def test_read_csv_gz_bytes_roundtrip(tmp_path: Path):
    csv = b'player_id,name\n1,Ada\n2,Ben\n'
    payload = gzip.compress(csv)
    frame = read_csv_gz_bytes(payload)
    assert list(frame.columns) == ["player_id", "name"]
    assert len(frame) == 2
    (tmp_path / "players.csv.gz").write_bytes(payload)
    again = pd.read_csv(tmp_path / "players.csv.gz")
    assert len(again) == 2


def test_missing_bronze_tables_detects_absent_parquet(tmp_path: Path):
    (tmp_path / "bronze_competitions.parquet").write_text("x")
    assert bronze_table_present("competitions", local_dir=tmp_path)
    assert not bronze_table_present("club_games", local_dir=tmp_path)
    missing = missing_bronze_tables(EXTENDED_BRONZE_TABLES, local_dir=tmp_path)
    assert "club_games" in missing
    assert "competitions" not in missing
    assert set(EXTENDED_BRONZE_TABLES) <= {
        "competitions",
        "clubs",
        "players",
        "player_valuations",
        "transfers",
        "appearances",
        "games",
        "club_games",
    }
