"""Reproducible, dependency-free SVG portfolio reports from the real offline pipeline.

python scripts/build_portfolio_preview.py --write    # intentionally update committed assets
python scripts/build_portfolio_preview.py --verify   # compare with freshly generated data
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from auction_pipeline.pipeline import _read_source, run  # noqa: E402

OUTPUTS = (
    "examples/portfolio_summary.json",
    "docs/assets/auction-pipeline-overview.svg",
    "docs/assets/auction-sources-synthetic.svg",
    "docs/assets/auction-conflict-synthetic.svg",
)


def _txt(x: object) -> str:
    return escape(str(x), {'"': '&quot;'})


def _t(x: int, y: int, text: str, size: int = 18, color: str = "#f0f5fd", weight: int = 400, anchor: str = "start") -> str:
    return f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-family="Arial, sans-serif" font-size="{size}" font-weight="{weight}" fill="{color}">{_txt(text)}</text>'


def _svg(title: str, elements: list[str], height: int = 460) -> str:
    base = [
        f'<svg xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{_txt(title)}" viewBox="0 0 940 {height}">',
        f'<rect width="940" height="{height}" rx="20" fill="#101d2d"/>',
        '<rect x="24" y="24" width="892" height="4" rx="2" fill="#36c0aa"/>',
        _t(40, 74, title, 29, weight=700),
        _t(40, 101, 'FICTIONAL INPUTS • VERIFIED OFFLINE PYTHON OUTPUT • NO REAL PROPERTY DATA', 12, '#aabdd1', 600),
        *elements,
        _t(40, height - 24, 'Synthetic demonstration only • Not a source of property or legal verification', 13, '#aabdd1'),
        '</svg>',
    ]
    return '\n'.join(base) + '\n'


def build_assets() -> dict[str, bytes]:
    manifest = json.loads((ROOT / "fixtures/sources.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as temporary:
        out = Path(temporary) / "pipeline"
        summary = run(ROOT / "fixtures/sources.json", out)
        with (out / "normalized.csv").open(encoding="utf-8", newline="") as file:
            canon = list(csv.DictReader(file))
        rejected = [json.loads(line) for line in (out / "rejected.jsonl").read_text(encoding="utf-8").splitlines()]
        conflicts = [json.loads(line) for line in (out / "conflicts.jsonl").read_text(encoding="utf-8").splitlines()]
        chunks = [json.loads(line) for line in (out / "rag_chunks.jsonl").read_text(encoding="utf-8").splitlines()]
    inputs = {source["name"]: len(_read_source(ROOT / "fixtures" / source["file"], source["kind"])) for source in manifest["sources"]}
    winners = Counter(item["source_name"] for item in canon)
    rejection_count = Counter(item["source_name"] for item in rejected)
    countries = dict(sorted(Counter(item["country"] for item in canon).items()))
    details = {
        "classification": "synthetic_unverified",
        "pipeline_summary": summary,
        "sources": [
            {"source_name": source["name"], "kind": source["kind"],
             "rows_seen": inputs[source["name"]],
             "canonical_winners": winners[source["name"]],
             "rejected": rejection_count[source["name"]]}
            for source in manifest["sources"]
        ],
        "canonical_by_country": countries,
        "conflicts": [
            {"record_key": x["record_key"], "previous_source": x["previous_source"],
             "incoming_source": x["incoming_source"], "winner_source": x["winner_source"],
             "resolution": x["resolution"], "differences": x["differences"]}
            for x in conflicts
        ],
    }
    assert summary["canonical_properties"] == len(canon) == len(chunks)
    assert summary["source_rows"] == sum(inputs.values())
    assert summary["rejected_rows"] == len(rejected)
    assert summary["conflicts"] == len(conflicts)

    cards = [
        ("Source rows", summary["source_rows"], "#39bdd5"),
        ("Canonical", summary["canonical_properties"], "#37d2aa"),
        ("Rejected", summary["rejected_rows"], "#edb96a"),
        ("Conflicts", summary["conflicts"], "#e48a8f"),
        ("RAG snippets", summary["rag_chunks"], "#a8a2ff"),
    ]
    one = []
    for idx, (name, number, color) in enumerate(cards):
        x = 40 + idx * 178
        one += [f'<rect x="{x}" y="141" width="166" height="120" rx="12" fill="#20344d"/>',
                _t(x + 15, 185, number, 38, color, 700),
                _t(x + 15, 224, name, 16, '#e4edf7', 600)]
    one += [_t(40, 315, '7 input records across three fictional sources', 20, '#e4edf7', 600),
            _t(40, 353, 'Rejects and conflicts are event counts, not independent properties.', 16, '#aabdd1'),
            _t(40, 390, 'Output: curated SQLite snapshot, CSV, exceptions and sourced text chunks.', 16, '#aabdd1')]
    overview = _svg('Auction data pipeline • quality overview', one)

    two = [_t(40, 148, 'Source', 17, '#dce9f5', 700),
           _t(410, 148, 'Rows read', 17, '#dce9f5', 700),
           _t(675, 148, 'Final canonical winners', 17, '#dce9f5', 700)]
    max_count = max([1, *inputs.values()])
    for idx, name in enumerate(inputs):
        y = 198 + idx * 78
        two += [_t(40, y + 8, name.replace('example_', '')[:30], 17, '#e4edf7'),
                f'<rect x="410" y="{y - 15}" width="190" height="22" rx="6" fill="#233951"/>',
                f'<rect x="410" y="{y - 15}" width="{int(190 * inputs[name] / max_count)}" height="22" rx="6" fill="#39bdd5"/>',
                _t(618, y + 3, inputs[name], 16, '#e4edf7'),
                f'<rect x="675" y="{y - 15}" width="145" height="22" rx="6" fill="#233951"/>',
                f'<rect x="675" y="{y - 15}" width="{int(145 * winners[name] / max_count)}" height="22" rx="6" fill="#37d2aa"/>',
                _t(840, y + 3, winners[name], 16, '#e4edf7')]
    two += [_t(40, 433, 'Winner counts show final records only; some input rows were rejected or superseded.', 15, '#aabdd1')]
    sources_svg = _svg('Source contribution • read vs canonical', two, 500)

    three = []
    if conflicts:
        for idx, item in enumerate(conflicts[:3]):
            first_value, next_value = item['differences'].get('price_eur', ('N/A', 'N/A'))
            y = 170 + idx * 120
            three += [f'<rect x="40" y="{y - 45}" width="860" height="104" rx="12" fill="#20344d"/>',
                      _t(58, y - 12, 'Property key: ' + item['record_key'], 16, '#aabdd1'),
                      _t(58, y + 22, 'Previous: EUR ' + first_value, 20, '#edb96a', 700),
                      _t(475, y + 22, 'Incoming: EUR ' + next_value, 20, '#37d2aa', 700),
                      _t(58, y + 49, 'Winner: ' + item['winner_source'], 14, '#e4edf7')]
        three += [_t(40, 433, 'Differences require source review; newest observation is selected, not legally verified.', 15, '#aabdd1')]
    else:
        three = [_t(40, 220, 'No conflicting values in this synthetic fixture.', 22)]
    conflict_svg = _svg('Cross-source price discrepancy • provenance', three, 500)
    return {
        OUTPUTS[0]: (json.dumps(details, ensure_ascii=False, indent=2) + '\n').encode('utf-8'),
        OUTPUTS[1]: overview.encode('utf-8'),
        OUTPUTS[2]: sources_svg.encode('utf-8'),
        OUTPUTS[3]: conflict_svg.encode('utf-8'),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--write', action='store_true', help='regenerate committed synthetic assets')
    group.add_argument('--verify', action='store_true', help='compare fresh pipeline outputs to committed assets')
    options = parser.parse_args()
    assets = build_assets()
    for relative, data in assets.items():
        output = ROOT / relative
        if relative.endswith('.svg'):
            ET.fromstring(data)  # enforce valid SVG XML
        if options.write:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_bytes(data)
            print(f'WROTE {relative} ({len(data)} bytes)')
        elif not output.exists() or output.read_bytes() != data:
            raise SystemExit(f'FAILED exact regeneration: {relative}; run --write and review the change')
        else:
            print(f'VERIFIED {relative}')
    print(f'{len(assets)} synthetic assets validated against real offline outputs.')


if __name__ == '__main__':
    main()
