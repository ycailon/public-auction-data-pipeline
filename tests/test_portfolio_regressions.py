"""Offline regressions for cross-source provenance and safe snapshot publishing."""

import csv
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from auction_pipeline.pipeline import PipelineError, normalize, parse_eu_decimal, run

ROOT = Path(__file__).resolve().parents[1]
BASE_RECORD = {
    'country': 'HR', 'cadastre_id': 'HR-7788', 'source_record_id': 'P-44',
    'title': 'Fictional property', 'auction_date': '20.11.2026',
    'price_eur': '125.000,00', 'area_sqm': '82,50', 'language': 'hr',
}


def source(name, observed_at, file_name, kind='json'):
    return {'name': name, 'observed_at': observed_at, 'file': file_name,
            'kind': kind, 'source_url': 'https://example.org/auctions'}


def manifest(directory, definitions, listings=None):
    directory = Path(directory)
    if listings is not None:
        for name, items in listings.items():
            (directory / name).write_text(json.dumps(items), encoding='utf-8')
    path = directory / 'sources.json'
    path.write_text(json.dumps({'sources': definitions}), encoding='utf-8')
    return path


class TestAuctionPortfolioRegressions(unittest.TestCase):
    def test_offset_comparisons_use_utc_instant_not_string_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = source('old', '2026-10-10T10:00:00+02:00', 'old.json'), source('new', '2026-10-10T09:00:00+00:00', 'new.json')
            path = manifest(tmp, [a, b], {'old.json': [BASE_RECORD], 'new.json': [{**BASE_RECORD, 'price_eur': '127.500,00'}]})
            out = Path(tmp) / 'output'
            run(path, out)
            with (out / 'normalized.csv').open(newline='', encoding='utf-8') as file:
                rec = next(csv.DictReader(file))
            self.assertEqual(rec['source_name'], 'new')
            conflict = json.loads((out / 'conflicts.jsonl').read_text().strip())
            self.assertEqual(conflict['winner_source'], 'new')
            self.assertEqual(conflict['previous_observed_at'], '2026-10-10T08:00:00+00:00')
            self.assertEqual(conflict['incoming_observed_at'], '2026-10-10T09:00:00+00:00')

    def test_equal_instant_preserves_first_seen_on_tie(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = source('first', '2026-10-10T10:00:00+02:00', 'a.json'), source('second', '2026-10-10T08:00:00Z', 'b.json')
            path = manifest(tmp, [a, b], {'a.json': [BASE_RECORD], 'b.json': [{**BASE_RECORD, 'price_eur': '150.000,00'}]})
            out = Path(tmp) / 'out'
            run(path, out)
            with (out / 'normalized.csv').open(newline='', encoding='utf-8') as file:
                self.assertEqual(next(csv.DictReader(file))['source_name'], 'first')
            conflict = json.loads((out / 'conflicts.jsonl').read_text().strip())
            self.assertEqual(conflict['winner_source'], 'first')
            self.assertEqual(conflict['resolution'], 'first_seen_tie')

    def test_malformed_numeric_grouping_is_rejected(self):
        malformed = ['12.34.567,89', '1,23,456.78', '1.23.45', '1,2,3', '12 34,56',
                     '12.34,56', '1234.567', '1,234.5.6', '1€2', '1,000,00', '5e3']
        for value in malformed:
            with self.subTest(value=value), self.assertRaises(PipelineError):
                parse_eu_decimal(value)

    def test_supported_locale_values_remain_accepted(self):
        accepted = {'1.250.000,00': '1250000.00', '1,250,000.00': '1250000.00',
                    '145 000,50': '145000.50', '1.234': '1234.00',
                    '1,234': '1234.00', '82,50': '82.50', '0,50': '0.50',
                    '€ 120,00': '120.00', '120.00 €': '120.00'}
        for value, expected in accepted.items():
            with self.subTest(value=value):
                self.assertEqual(parse_eu_decimal(value), expected)

    def test_malformed_manifest_and_source_definitions_fail_explicitly(self):
        bad_sources = [None, 3, 'not-an-object', {'file': 'a.json', 'kind': 'json'},
                       {'name': 'x', 'kind': 'xml', 'file': 'a.json'},
                       {'name': 'x', 'kind': 'json', 'file': ''},
                       {**source('x', 'no-date', 'a.json')},
                       {**source('x', '2026-10-10T00:00:00', 'a.json')},
                       {**source('x', '2026-10-10T00:00:00Z', 'a.json'), 'mapping': {'price_eur': 123}}]
        with tempfile.TemporaryDirectory() as tmp:
            for item in bad_sources:
                with self.subTest(item=item):
                    target = manifest(tmp, [item])
                    with self.assertRaises(PipelineError):
                        run(target, Path(tmp) / 'out')
            target = Path(tmp) / 'sources.json'
            for bad_manifest in [[], None, {}, {'sources': 'not a list'}]:
                target.write_text(json.dumps(bad_manifest), encoding='utf-8')
                with self.subTest(manifest=bad_manifest), self.assertRaises(PipelineError):
                    run(target, Path(tmp) / 'out')

    def test_empty_source_list_produces_empty_valid_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = manifest(tmp, [])
            out = Path(tmp) / 'out'
            result = run(path, out)
            self.assertEqual(result['canonical_properties'], 0)
            with sqlite3.connect(out / 'auctions.sqlite') as db:
                self.assertEqual(db.execute('select count(*) from auctions').fetchone()[0], 0)
            self.assertEqual((out / 'rag_chunks.jsonl').read_text(), '')

    def test_invalid_source_manifest_preserves_previous_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            run(ROOT / 'fixtures/sources.json', out)
            before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
            malformed = manifest(tmp, [source('invalid', '2026-10-10T00:00:00Z', 'missing.json')])
            with self.assertRaises(PipelineError):
                run(malformed, out)
            self.assertEqual(before, {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()})

    def test_database_stage_failure_preserves_previous_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            run(ROOT / 'fixtures/sources.json', out)
            before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
            with patch('auction_pipeline.pipeline.sqlite3.connect', side_effect=sqlite3.OperationalError('simulated disk failure')):
                with self.assertRaises(sqlite3.OperationalError):
                    run(ROOT / 'fixtures/sources.json', out)
            self.assertEqual(before, {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()})

    def test_publish_failure_rolls_back_previous_managed_artifacts(self):
        from auction_pipeline import pipeline
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            run(ROOT / 'fixtures/sources.json', out)
            before = {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()}
            replace = pipeline.os.replace

            def fail_database_publish(source, destination):
                if str(destination).endswith('auctions.sqlite'):
                    raise OSError('simulated publication interruption')
                return replace(source, destination)

            with patch('auction_pipeline.pipeline.os.replace', side_effect=fail_database_publish):
                with self.assertRaisesRegex(OSError, 'simulated publication interruption'):
                    run(ROOT / 'fixtures/sources.json', out)
            self.assertEqual(before, {p.name: p.read_bytes() for p in out.iterdir() if p.is_file()})

    def test_conflict_has_winner_and_observation_context(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            run(ROOT / 'fixtures/sources.json', out)
            event = json.loads((out / 'conflicts.jsonl').read_text().strip())
            self.assertEqual(event['winner_source'], 'example_partner_feed')
            self.assertEqual(event['resolution'], 'incoming_newer')
            self.assertIn('previous_observed_at', event)
            self.assertIn('incoming_observed_at', event)

    def test_rag_chunks_retain_record_provenance_and_quality_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            run(ROOT / 'fixtures/sources.json', out)
            chunks = [json.loads(x) for x in (out / 'rag_chunks.jsonl').read_text().splitlines()]
            self.assertEqual(len(chunks), 5)
            for chunk in chunks:
                self.assertEqual(chunk['verification_status'], 'synthetic_unverified')
                self.assertTrue(chunk['source_record_id'])
                self.assertTrue(chunk['observed_at'])
                self.assertTrue(chunk['source_name'])
            conflicted = next(x for x in chunks if x['source_record_id'] == 'P-44')
            self.assertTrue(conflicted['has_reported_conflict'])

    def test_rerun_is_byte_reproducible_and_sql_matches_csv(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'out'
            run(ROOT / 'fixtures/sources.json', out)
            original = {x.name: x.read_bytes() for x in out.iterdir() if x.suffix in {'.csv', '.jsonl', '.json'}}
            run(ROOT / 'fixtures/sources.json', out)
            self.assertEqual(original, {x.name: x.read_bytes() for x in out.iterdir() if x.suffix in {'.csv', '.jsonl', '.json'}})
            with (out / 'normalized.csv').open(newline='', encoding='utf-8') as fh:
                csv_rows = {x['record_key']: x for x in csv.DictReader(fh)}
            with sqlite3.connect(out / 'auctions.sqlite') as db:
                db.row_factory = sqlite3.Row
                sql_rows = [dict(x) for x in db.execute('select * from auctions')]
            self.assertEqual({x['record_key']: x for x in sql_rows}, csv_rows)
