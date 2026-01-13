# Zoho Deluge Documentation Scraper

This script scrapes all documentation pages from the Zoho Deluge help site and converts them to markdown files.

## Claude LLM Config

Once you have the full documentation on your filesystem, you can configure the built in `fileSystem` connector in the Settings > Connector to use your Zoho documentation.

Or create an MCP documentation.

## Prerequisities

To install the Python package manager uv, use the official installer script for macOS/Linux (curl -LsSf https://astral.sh/uv/install.sh | sh)

## Setup

1. Install Python dependencies:
```bash
uv pip install -r requirements.txt
```

2. Install Playwright browsers:
```bash
playwright install chromium
```

## Usage

Run the scraper:
```bash
python scrape_deluge_docs.py
```

The script will:
1. Load the main help page at https://www.zoho.com/deluge/help/
2. Extract all links containing `/help` from the `help-menu-panel` CSS class
3. Expand any collapsible sections to ensure all links are found
4. For each link, extract content from the `help-content-inner-wrap` CSS class
5. Convert the HTML content to markdown
6. Save each page as a `.md` file in the `output/` folder, named based on the page title

## Output

All scraped documentation will be saved in the `output/` directory with filenames derived from the HTML page titles.
