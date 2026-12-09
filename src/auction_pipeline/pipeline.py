"""Provenance-preserving normalization for fictional cross-border auction listings.

No network requests. Not a production scraper or legal/property registry verifier.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import shutil
import sqlite3
import tempfile
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

COLUMNS = ("record_key", "country", "cadastre_id", "title", "auction_date", "price_eur", "area_sqm", "language", "source_name", "source_record_id", "source_url", "observed_at")


class PipelineError(ValueError):
    pass


class AuctionCardParser(HTMLParser):
    """Read declared `data-*` attributes from a small illustrative card layout."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.records: list[dict[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrib = dict(attrs)
        if tag == "article" and "auction-card" in (attrib.get("class") or "").split():
            self.records.append({key.removeprefix("data-"): val for key, val in attrib.items()
                                 if key.startswith("data-") and isinstance(val, str)})


def _read_source(path: Path, kind: str) -> list[dict[str, Any]]:
    if kind == "csv":
        with path.open(encoding="utf-8-sig", newline="") as handle:
            return list(csv.DictReader(handle))
    if kind == "json":
        obj = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(obj, list) or not all(isinstance(x, dict) for x in obj):
            raise PipelineError("JSON input must be a list of objects")
        return obj
    if kind == "html":
        parser = AuctionCardParser()
        parser.feed(path.read_text(encoding="utf-8"))
        return parser.records
    raise PipelineError(f"unsupported source type: {kind}")


def parse_eu_decimal(val: Any) -> str:
    """Normalize supported EU/US separators without silently deleting bad groups.

    A lone separator followed by three digits is treated as a grouping marker;
    two or fewer digits indicate decimal cents. This is a deliberate, documented
    convention for ambiguous values, not automatic locale detection.
    """
    if isinstance(val, bool) or val is None:
        raise PipelineError("missing numeric value")
    raw = str(val).replace("\u00a0", " ").strip()
    if raw.startswith("€"):
        raw = raw[1:].strip()
    if raw.endswith("€"):
        raw = raw[:-1].strip()
    if not raw or "€" in raw:
        raise PipelineError("invalid numeric value")
    if " " in raw:
        # Spaces must be genuine three-digit thousands separators.
        if not re.fullmatch(r"[0-9]{1,3}(?: [0-9]{3})+(?:[,.][0-9]{1,2})?", raw):
            raise PipelineError("invalid numeric grouping")
        raw = raw.replace(" ", "")

    if "," in raw and "." in raw:
        decimal_mark = "," if raw.rfind(",") > raw.rfind(".") else "."
        grouping_mark = "." if decimal_mark == "," else ","
        pattern = (
            rf"[0-9]{{1,3}}(?:{re.escape(grouping_mark)}[0-9]{{3}})+"
            rf"{re.escape(decimal_mark)}[0-9]{{1,2}}"
        )
        if not re.fullmatch(pattern, raw):
            raise PipelineError("invalid numeric grouping")
        cleaned = raw.replace(grouping_mark, "").replace(decimal_mark, ".")
    elif "," in raw or "." in raw:
        mark = "," if "," in raw else "."
        parts = raw.split(mark)
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            if 1 <= len(parts[1]) <= 2:
                cleaned = parts[0] + "." + parts[1]
            elif len(parts[1]) == 3 and 1 <= len(parts[0]) <= 3:
                cleaned = "".join(parts)
            else:
                raise PipelineError("invalid numeric grouping")
        elif len(parts) > 2 and re.fullmatch(
            rf"[0-9]{{1,3}}(?:{re.escape(mark)}[0-9]{{3}})+", raw
        ):
            cleaned = "".join(parts)
        else:
            raise PipelineError("invalid numeric grouping")
    elif raw.isascii() and raw.isdigit():
        cleaned = raw
    else:
        raise PipelineError("invalid numeric value")
    try:
        number = Decimal(cleaned)
    except InvalidOperation as exc:
        raise PipelineError("invalid decimal") from exc
    if not number.is_finite() or number <= 0 or number > 10**12:
        raise PipelineError("amount outside expected range")
    return str(number.quantize(Decimal("0.01")))


def _observed_utc(value: Any) -> str:
    if not isinstance(value, str):
        raise PipelineError("source observed_at must be an ISO timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PipelineError("invalid source observed_at") from exc
    if parsed.tzinfo is None:
        raise PipelineError("source observed_at needs timezone")
    return parsed.astimezone(timezone.utc).isoformat()


def _validate_manifest(obj: Any, base: Path) -> list[dict[str, Any]]:
    if not isinstance(obj, dict) or not isinstance(obj.get("sources"), list):
        raise PipelineError("manifest requires list of sources")
    sources = obj["sources"]
    for index, source in enumerate(sources, start=1):
        if not isinstance(source, dict):
            raise PipelineError(f"source {index} must be an object")
        # Reject traversal even if another source field is also malformed.
        if isinstance(source.get("file"), str) and source["file"].strip():
            if not (base / source["file"]).resolve().is_relative_to(base):
                raise PipelineError("source path escapes fixture directory")
        for field in ("name", "file", "kind", "source_url", "observed_at"):
            if not isinstance(source.get(field), str) or not source[field].strip():
                raise PipelineError(f"source {index} requires nonempty {field}")
        if source["kind"] not in {"csv", "json", "html"}:
            raise PipelineError(f"unsupported source type: {source['kind']}")
        if not source["source_url"].startswith(
            ("https://example.org/", "https://example.com/")
        ):
            raise PipelineError("demo source URL must be on an example domain")
        _observed_utc(source["observed_at"])
        mapping = source.get("mapping", {})
        if not isinstance(mapping, dict) or any(
            not isinstance(key, str) or not key.strip() or
            not isinstance(value, str) or not value.strip()
            for key, value in mapping.items()
        ):
            raise PipelineError(f"invalid mapping in source {index}")
    return sources


def parse_date(val: Any) -> str:
    if not isinstance(val, str):
        raise PipelineError("missing auction date")
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y"):
        try:
            return datetime.strptime(val.strip(), fmt).date().isoformat()
        except ValueError:
            continue
    raise PipelineError("unrecognized auction date")


def normalize(raw: dict[str, Any], source: dict[str, str]) -> dict[str, str]:
    mapping = source.get("mapping", {})
    if not isinstance(mapping, dict):
        raise PipelineError("mapping must be an object")
    def pick(field):
        return raw.get(mapping.get(field, field))
    country = str(pick("country") or "").upper().strip()
    if country not in {"HR", "DE", "FR", "IT", "AT"}:
        raise PipelineError("unsupported country")
    ident = str(pick("cadastre_id") or "").strip().upper()
    source_id = str(pick("source_record_id") or "").strip()
    title = str(pick("title") or "").strip()
    lang = str(pick("language") or "").lower().strip()
    if not ident or len(ident) > 100 or not re.fullmatch(r"[A-Z0-9-]+", ident):
        raise PipelineError("invalid cadastre reference")
    if not source_id or len(source_id) > 120 or not title or len(title) > 200:
        raise PipelineError("missing source ID or title")
    if lang not in {"hr", "de", "fr", "it", "en"}:
        raise PipelineError("unrecognized language")
    record_key = hashlib.sha256(f"{country}:{ident}".encode()).hexdigest()[:20]
    auction_date = parse_date(pick("auction_date"))
    price = parse_eu_decimal(pick("price_eur"))
    area = parse_eu_decimal(pick("area_sqm"))
    observed_at = _observed_utc(source.get("observed_at"))
    root = str(source.get("source_url", ""))
    if not root.startswith(("https://example.org/", "https://example.com/")):
        raise PipelineError("demo source URL must be on an example domain")
    return dict(record_key=record_key, country=country, cadastre_id=ident,
                title=title, auction_date=auction_date, price_eur=price,
                area_sqm=area, language=lang, source_name=str(source["name"]),
                source_record_id=source_id, source_url=root, observed_at=observed_at)


def _stage_files(
    stage: Path,
    normalized: dict[str, dict[str, str]],
    rejected: list[dict[str, Any]],
    conflicts: list[dict[str, Any]],
    raw_count: int,
) -> dict[str, int]:
    """Build the full coherent snapshot before touching the published output."""
    with (stage / "normalized.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(sorted(normalized.values(), key=lambda x: x["record_key"]))
    _jsonl(stage / "rejected.jsonl", rejected)
    _jsonl(stage / "conflicts.jsonl", conflicts)
    conflict_keys = {item["record_key"] for item in conflicts}
    chunks = [
        {
            "record_key": r["record_key"],
            "text": (
                f"{r['title']}. Auction date: {r['auction_date']}. "
                f"Price: EUR {r['price_eur']}. Area: {r['area_sqm']} sqm."
            ),
            "source_url": r["source_url"],
            "source_name": r["source_name"],
            "source_record_id": r["source_record_id"],
            "observed_at": r["observed_at"],
            "language": r["language"],
            "has_reported_conflict": r["record_key"] in conflict_keys,
            "verification_status": "synthetic_unverified",
        }
        for r in sorted(normalized.values(), key=lambda x: x["record_key"])
    ]
    _jsonl(stage / "rag_chunks.jsonl", chunks)
    with sqlite3.connect(stage / "auctions.sqlite") as db:
        db.execute("""CREATE TABLE auctions (
            record_key TEXT PRIMARY KEY, country TEXT, cadastre_id TEXT, title TEXT,
            auction_date TEXT, price_eur TEXT, area_sqm TEXT, language TEXT,
            source_name TEXT, source_record_id TEXT, source_url TEXT, observed_at TEXT
        )""")
        db.executemany(
            "INSERT INTO auctions VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
            [tuple(row[col] for col in COLUMNS) for row in normalized.values()],
        )
    summary = {
        "source_rows": raw_count,
        "canonical_properties": len(normalized),
        "rejected_rows": len(rejected),
        "conflicts": len(conflicts),
        "rag_chunks": len(chunks),
    }
    (stage / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    return summary


def _publish_snapshot(stage: Path, output: Path) -> None:
    """Replace only managed artifacts; restore previous files if publication errors.

    An OS crash between file moves cannot be made multi-file atomic on ordinary
    filesystems. The summary marker is therefore published last.
    """
    artifacts = (
        "normalized.csv", "rejected.jsonl", "conflicts.jsonl",
        "rag_chunks.jsonl", "auctions.sqlite", "summary.json",
    )
    backup = stage / "backup"
    backup.mkdir()
    output.mkdir(parents=True, exist_ok=True)
    replaced: list[str] = []
    try:
        for name in artifacts:
            previous = output / name
            if previous.exists():
                shutil.copy2(previous, backup / name)
            os.replace(stage / name, previous)
            replaced.append(name)
    except OSError:
        for name in reversed(replaced):
            target, prior = output / name, backup / name
            if prior.exists():
                os.replace(prior, target)
            else:
                target.unlink(missing_ok=True)
        raise


def run(manifest_path: str | Path, output_dir: str | Path) -> dict[str, int]:
    """Create a complete snapshot from explicit local fixture sources only."""
    manifest_path = Path(manifest_path).resolve()
    base = manifest_path.parent
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PipelineError(f"cannot read source manifest: {exc}") from exc
    sources = _validate_manifest(manifest, base)
    normalized: dict[str, dict[str, str]] = {}
    rejected: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    raw_count = 0
    for source in sources:
        # Fixture inputs cannot escape the specified manifest folder.
        path = (base / source["file"]).resolve()
        if not path.is_relative_to(base):
            raise PipelineError("source path escapes fixture directory")
        try:
            records = _read_source(path, source["kind"])
        except (OSError, json.JSONDecodeError) as exc:
            raise PipelineError(f"cannot read source {source['name']}: {exc}") from exc
        for index, raw in enumerate(records, start=1):
            raw_count += 1
            try:
                record = normalize(raw, source)
            except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                rejected.append({
                    "source_name": source["name"],
                    "source_row": index,
                    "reason": str(exc),
                })
                continue
            key = record["record_key"]
            previous = normalized.get(key)
            if previous is not None:
                changed = {
                    col: [previous[col], record[col]]
                    for col in ("price_eur", "auction_date", "area_sqm")
                    if previous[col] != record[col]
                }
                incoming_newer = record["observed_at"] > previous["observed_at"]
                if changed:
                    conflicts.append({
                        "record_key": key,
                        "previous_source": previous["source_name"],
                        "incoming_source": record["source_name"],
                        "previous_observed_at": previous["observed_at"],
                        "incoming_observed_at": record["observed_at"],
                        "winner_source": record["source_name"] if incoming_newer else previous["source_name"],
                        "resolution": (
                            "incoming_newer" if incoming_newer else
                            "first_seen_tie" if record["observed_at"] == previous["observed_at"] else
                            "previous_newer"
                        ),
                        "differences": changed,
                    })
                if incoming_newer:
                    normalized[key] = record
            else:
                normalized[key] = record

    output = Path(output_dir).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=f".{output.name}.stage-", dir=output.parent) as folder:
        stage = Path(folder)
        summary = _stage_files(stage, normalized, rejected, conflicts, raw_count)
        _publish_snapshot(stage, output)
    return summary


def _jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
