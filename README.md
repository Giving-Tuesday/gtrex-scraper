# GTRex Scraper

A Python tool for scraping Google Scholar search results and enriching them with metadata from Zotero's translation server.

- [GTRex Scraper](#gtrex-scraper)
  - [Project Structure](#project-structure)
  - [Setup](#setup)
  - [Usage](#usage)
  - [Requirements](#requirements)

## Project Structure

```
gtrex-scraper/
├── src/
│   └── gtrex_scraper/
│       ├── __init__.py
│       └── scraper.py
├── translation-server/     # Zotero translation server
├── .env                   # Environment variables
├── pyproject.toml         # Project dependencies
└── README.md
```

## Setup

1. Clone the repository:
```bash
git clone https://github.com/GivingTuesday/gtrex-scraper.git
cd gtrex-scraper
```

2. Install dependencies:
```bash
pip install poetry
poetry install
```

3. Set up environment variables in `.env`:
```
AWS_ACCESS_KEY_ID=
AWS_SECRET_ACCESS_KEY=
OPENAI_API_KEY=
```

4. Start the Zotero translation server:
```shell
cd translation-server
npm install
npm start
```

## Usage

Basic usage example:

```python
from gtrex_scraper.scraper import GoogleScholarScraper

# Initialize scraper
scraper = GoogleScholarScraper()

# Get search results
results = scraper.get_search_results("philanthropy")

# Parse results into DataFrame
df = scraper.parse_search_results(results)

# Enrich with Zotero metadata
zotero_df = scraper.get_zotero_metadata(df)
```

## Requirements

- Python 3.13
- AWS account for IP rotation
- Node.js (for Zotero translation server)
- OpenAI API key
