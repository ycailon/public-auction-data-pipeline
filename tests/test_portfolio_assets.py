"""Ensure portfolio artifacts stay sourced from the executable Python pipeline."""

import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestPortfolioAssets(unittest.TestCase):
    def test_portfolio_assets_match_fresh_pipeline_run(self):
        result = subprocess.run([sys.executable, 'scripts/build_portfolio_preview.py', '--verify'],
                                cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_svg_assets_are_valid_and_identified_as_synthetic(self):
        for name in ('auction-pipeline-overview.svg', 'auction-sources-synthetic.svg', 'auction-conflict-synthetic.svg'):
            with self.subTest(name=name):
                svg = ROOT / 'docs/assets' / name
                self.assertTrue(svg.is_file())
                xml = ET.parse(svg).getroot()
                self.assertEqual(xml.attrib.get('viewBox', '').split()[:2], ['0', '0'])
                self.assertIn('Synthetic demonstration', svg.read_text(encoding='utf-8'))

    def test_repo_compiles_without_paid_dependencies(self):
        result = subprocess.run([sys.executable, '-m', 'compileall', '-q', 'src', 'tests', 'scripts'],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
