"""Bronze ingest from the public Cloudflare R2 snapshot (no authentication)."""

from __future__ import annotations

import gzip
import io
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin

import pandas as pd
import requests

from moneyball_fabric.config import (
    BRONZE_TABLES,
    EXTENDED_BRONZE_TABLES,
    HTTP_USER_AGENT,
    R2_BASE_URL,
    SNAPSHOT_CUTOFF,
)

DEFAULT_TIMEOUT = 120


@dataclass
class IngestMeta:
    table_name: str
    source_url: str
    etag: str | None
    last_modified: str | None
    content_length: int | None
    row_count: int
    snapshot_cutoff: str
    ingested_at: str
    status_code: int


def table_url(table_name: str, base_url: str = R2_BASE_URL) -> str:
    filename = f"{table_name}.csv.gz"
    if not base_url.endswith("/"):
        base_url = base_url + "/"
    return urljoin(base_url, filename)


def _headers() -> dict[str, str]:
    return {"User-Agent": HTTP_USER_AGENT, "Accept": "application/gzip,application/octet-stream,*/*"}


def fetch_headers(url: str, session: requests.Session | None = None) -> dict[str, Any]:
    client = session or requests.Session()
    response = client.head(url, headers=_headers(), timeout=DEFAULT_TIMEOUT, allow_redirects=True)
    if response.status_code >= 400:
        response = client.get(
            url, headers=_headers(), timeout=DEFAULT_TIMEOUT, stream=True, allow_redirects=True
        )
        response.close()
    return {
        "status_code": response.status_code,
        "etag": response.headers.get("ETag"),
        "last_modified": response.headers.get("Last-Modified"),
        "content_length": int(response.headers["Content-Length"])
        if response.headers.get("Content-Length")
        else None,
    }


def download_csv_gz(
    url: str,
    dest: Path | None = None,
    session: requests.Session | None = None,
) -> bytes:
    client = session or requests.Session()
    response = client.get(url, headers=_headers(), timeout=DEFAULT_TIMEOUT, allow_redirects=True)
    response.raise_for_status()
    payload = response.content
    if dest is not None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(payload)
    return payload


def read_csv_gz_bytes(payload: bytes, **read_csv_kwargs: Any) -> pd.DataFrame:
    with gzip.GzipFile(fileobj=io.BytesIO(payload), mode="rb") as handle:
        return pd.read_csv(handle, **read_csv_kwargs)


def stage_table(
    table_name: str,
    dest_dir: Path,
    *,
    base_url: str = R2_BASE_URL,
    session: requests.Session | None = None,
) -> tuple[Path, dict[str, Any]]:
    """Download a `.csv.gz` to landing storage and return HTTP metadata (no parse)."""
    url = table_url(table_name, base_url)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / f"{table_name}.csv.gz"
    header_meta = fetch_headers(url, session=session)
    download_csv_gz(url, dest=dest, session=session)
    return dest, {"table_name": table_name, "source_url": url, **header_meta}


def ingest_table(
    table_name: str,
    *,
    base_url: str = R2_BASE_URL,
    dest_dir: Path | None = None,
    session: requests.Session | None = None,
    reader: Callable[[bytes], pd.DataFrame] | None = None,
) -> tuple[pd.DataFrame, IngestMeta]:
    url = table_url(table_name, base_url)
    dest = dest_dir / f"{table_name}.csv.gz" if dest_dir is not None else None
    header_meta = fetch_headers(url, session=session)
    payload = download_csv_gz(url, dest=dest, session=session)
    frame = (reader or read_csv_gz_bytes)(payload)
    meta = IngestMeta(
        table_name=table_name,
        source_url=url,
        etag=header_meta.get("etag"),
        last_modified=header_meta.get("last_modified"),
        content_length=header_meta.get("content_length"),
        row_count=int(len(frame)),
        snapshot_cutoff=SNAPSHOT_CUTOFF["label"],
        ingested_at=datetime.now(UTC).replace(microsecond=0).isoformat(),
        status_code=int(header_meta.get("status_code") or 200),
    )
    return frame, meta


def ingest_all(
    tables: tuple[str, ...] = BRONZE_TABLES,
    *,
    base_url: str = R2_BASE_URL,
    dest_dir: Path | None = None,
    session: requests.Session | None = None,
) -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    frames: dict[str, pd.DataFrame] = {}
    records: list[dict[str, Any]] = []
    client = session or requests.Session()
    for table_name in tables:
        frame, meta = ingest_table(
            table_name, base_url=base_url, dest_dir=dest_dir, session=client
        )
        frames[table_name] = frame
        records.append(asdict(meta))
    return frames, pd.DataFrame.from_records(records)


def bronze_table_present(
    table_name: str,
    *,
    spark: Any = None,
    local_dir: Path | None = None,
) -> bool:
    """True when `bronze_{table_name}` already exists in the lakehouse or local dir."""
    qualified = table_name if table_name.startswith("bronze_") else f"bronze_{table_name}"
    if spark is not None:
        catalog = getattr(spark, "catalog", None)
        exists = getattr(catalog, "tableExists", None) if catalog is not None else None
        if callable(exists):
            try:
                if exists(qualified):
                    return True
            except Exception:
                pass
        try:
            spark.table(qualified).limit(0)
            return True
        except Exception:
            return False
    if local_dir is not None:
        return (Path(local_dir) / f"{qualified}.parquet").exists() or (
            Path(local_dir) / qualified
        ).exists()
    return False


def missing_bronze_tables(
    tables: tuple[str, ...] = EXTENDED_BRONZE_TABLES,
    *,
    spark: Any = None,
    local_dir: Path | None = None,
) -> list[str]:
    return [
        name
        for name in tables
        if not bronze_table_present(name, spark=spark, local_dir=local_dir)
    ]
