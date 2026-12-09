# Repository maintenance and publication

This project is already published at <https://github.com/ycailon/public-auction-data-pipeline>. It is not necessary to initialize a new empty repository.

## Safe maintenance steps

1. Create a feature branch from `main`.
2. Keep all sample property identifiers, URLs and financial amounts fictional; do not add scraped or licensed records without authorization.
3. Run the offline tests and preview verification commands in [docs/local-testing.md](docs/local-testing.md).
4. If deliberate changes to the demo alter the resulting counts, run `python scripts/build_portfolio_preview.py --write`, inspect the changed JSON/SVG files, and verify again.
5. Open a pull request describing changed business rules, data provenance, tests and limitations. Merge only after the checks pass.
6. Update any external portfolio site copy manually if the project story or visuals change.

No GitHub Actions, billing method, hosted cron, live scraping or cloud deployment is needed for this project. Production source licensing and legal due diligence are outside this repository; see [source quality and legal considerations](docs/source-quality-and-legal.md).
