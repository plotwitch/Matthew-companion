# Matthew-companion

A simple data import tool that supports importing data from CSV and JSON files.

## Features

- Import data from CSV files
- Import data from JSON files
- View data summaries
- Export data between formats (CSV ↔ JSON)
- Platform-aware companion data directory (configurable for Windows and Unix-like systems)
- List available data files in companion directory

## Installation

1. Clone the repository:
```bash
git clone https://github.com/plotwitch/Matthew-companion.git
cd Matthew-companion
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

## Configuration

The tool is configured to work with a companion data directory at:
- Windows: `C:\Companions\matthew-companion\matthew-companion`
- Unix/Linux/Mac: `~/Companions/matthew-companion/matthew-companion`

You can override this default location using the `--companion-dir` option.

## Usage

### List Available Files

List data files in the companion directory:
```bash
python import_data.py --list-files
```

List files in a custom directory:
```bash
python import_data.py --list-files --companion-dir "C:\MyData"
```

### Basic Import

Import a CSV file:
```bash
python import_data.py examples/sample_data.csv
```

Import a JSON file:
```bash
python import_data.py examples/sample_data.json
```

Import a file from the companion directory (by filename):
```bash
python import_data.py mydata.csv --companion-dir "C:\Companions\matthew-companion\matthew-companion"
```

### View Data Summary

Display a summary of the imported data:
```bash
python import_data.py examples/sample_data.csv --summary
```

### Export Data

Convert CSV to JSON:
```bash
python import_data.py examples/sample_data.csv --export-json output.json
```

Convert JSON to CSV:
```bash
python import_data.py examples/sample_data.json --export-csv output.csv
```

### Specify Format Explicitly

If the file extension doesn't match the content, specify the format:
```bash
python import_data.py mydata.txt --format csv
```

## Examples

The `examples/` directory contains sample data files you can use to test the import functionality:
- `sample_data.csv` - Sample CSV file
- `sample_data.json` - Sample JSON file

## Requirements

- Python 3.6+
- pandas >= 2.0.0