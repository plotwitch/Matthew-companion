#!/usr/bin/env python3
"""
Data Import Tool for Matthew Companion

This script provides functionality to import data from various file formats
including CSV and JSON files.
"""

import argparse
import json
import sys
import os
import platform
from pathlib import Path
from typing import Dict, List, Any

try:
    import pandas as pd
except ImportError:
    print("Error: pandas is required. Install it with: pip install pandas")
    sys.exit(1)


# Default companion directory (platform-aware)
# Note: The path structure 'matthew-companion/matthew-companion' follows the 
# companion directory structure specified in the requirements.
# On Windows: C:\Companions\matthew-companion\matthew-companion
# On Unix-like: ~/Companions/matthew-companion/matthew-companion
if platform.system() == 'Windows':
    DEFAULT_COMPANION_DIR = r"C:\Companions\matthew-companion\matthew-companion"
else:
    DEFAULT_COMPANION_DIR = str(Path.home() / "Companions" / "matthew-companion" / "matthew-companion")


class DataImporter:
    """Handles importing data from various file formats."""
    
    def __init__(self):
        self.data = None
        self.source_file = None
    
    def import_csv(self, file_path: str) -> pd.DataFrame:
        """
        Import data from a CSV file.
        
        Args:
            file_path: Path to the CSV file
            
        Returns:
            DataFrame containing the imported data
        """
        try:
            self.data = pd.read_csv(file_path)
            self.source_file = file_path
            print(f"Successfully imported {len(self.data)} rows from {file_path}")
            return self.data
        except FileNotFoundError:
            print(f"Error: File not found: {file_path}")
            sys.exit(1)
        except Exception as e:
            print(f"Error importing CSV: {e}")
            sys.exit(1)
    
    def import_json(self, file_path: str) -> pd.DataFrame:
        """
        Import data from a JSON file.
        
        Args:
            file_path: Path to the JSON file
            
        Returns:
            DataFrame containing the imported data
        """
        try:
            self.data = pd.read_json(file_path)
            self.source_file = file_path
            print(f"Successfully imported {len(self.data)} rows from {file_path}")
            return self.data
        except FileNotFoundError:
            print(f"Error: File not found: {file_path}")
            sys.exit(1)
        except Exception as e:
            print(f"Error importing JSON: {e}")
            sys.exit(1)
    
    def show_summary(self):
        """Display a summary of the imported data."""
        if self.data is None:
            print("No data has been imported yet.")
            return
        
        print("\n" + "="*50)
        print("DATA SUMMARY")
        print("="*50)
        print(f"Source: {self.source_file}")
        print(f"Rows: {len(self.data)}")
        print(f"Columns: {len(self.data.columns)}")
        print(f"\nColumn Names: {', '.join(self.data.columns)}")
        print("\nFirst 5 rows:")
        print(self.data.head())
        print("\nData Types:")
        print(self.data.dtypes)
        print("="*50 + "\n")
    
    def export_to_json(self, output_path: str):
        """Export the imported data to JSON format."""
        if self.data is None:
            print("No data to export.")
            return
        
        try:
            self.data.to_json(output_path, orient='records', indent=2)
            print(f"Data exported to {output_path}")
        except PermissionError:
            print(f"Error: Permission denied writing to {output_path}")
            sys.exit(1)
        except Exception as e:
            print(f"Error exporting to JSON: {e}")
            sys.exit(1)
    
    def export_to_csv(self, output_path: str):
        """Export the imported data to CSV format."""
        if self.data is None:
            print("No data to export.")
            return
        
        try:
            self.data.to_csv(output_path, index=False)
            print(f"Data exported to {output_path}")
        except PermissionError:
            print(f"Error: Permission denied writing to {output_path}")
            sys.exit(1)
        except Exception as e:
            print(f"Error exporting to CSV: {e}")
            sys.exit(1)


def list_companion_files(directory: str = None) -> List[str]:
    """
    List available data files in the companion directory.
    
    Args:
        directory: Optional directory path to scan (uses default if not provided)
        
    Returns:
        List of file paths
    """
    if directory is None:
        directory = DEFAULT_COMPANION_DIR
    
    dir_path = Path(directory)
    if not dir_path.exists():
        print(f"Companion directory not found: {directory}")
        return []
    
    files = []
    for ext in ['*.csv', '*.json']:
        files.extend(dir_path.glob(ext))
    
    return [str(f) for f in files]


def main():
    """Main entry point for the data import tool."""
    parser = argparse.ArgumentParser(
        description="Import and process data files for Matthew Companion"
    )
    parser.add_argument(
        "file",
        nargs="?",
        help="Path to the data file to import"
    )
    parser.add_argument(
        "--format",
        choices=["csv", "json", "auto"],
        default="auto",
        help="File format (default: auto-detect from extension)"
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Display a summary of the imported data"
    )
    parser.add_argument(
        "--export-json",
        metavar="OUTPUT",
        help="Export imported data to JSON file"
    )
    parser.add_argument(
        "--export-csv",
        metavar="OUTPUT",
        help="Export imported data to CSV file"
    )
    parser.add_argument(
        "--companion-dir",
        default=DEFAULT_COMPANION_DIR,
        help=f"Companion data directory (default: {DEFAULT_COMPANION_DIR})"
    )
    parser.add_argument(
        "--list-files",
        action="store_true",
        help="List available data files in the companion directory"
    )
    
    args = parser.parse_args()
    
    # Handle list files command
    if args.list_files:
        print(f"Scanning companion directory: {args.companion_dir}")
        files = list_companion_files(args.companion_dir)
        if files:
            print(f"\nFound {len(files)} data file(s):")
            for f in files:
                print(f"  - {f}")
        else:
            print("No data files found.")
        return
    
    # Check if file argument is provided
    if not args.file:
        parser.error("the following arguments are required: file (or use --list-files)")
        return
    
    # Validate file exists - check relative to companion dir if not absolute
    file_path = Path(args.file)
    if not file_path.exists():
        # Try relative to companion directory
        companion_file_path = Path(args.companion_dir) / args.file
        if companion_file_path.exists():
            file_path = companion_file_path
            args.file = str(file_path)
        else:
            print(f"Error: File not found: {args.file}")
            print(f"Also checked: {companion_file_path}")
            sys.exit(1)
    
    # Auto-detect format if needed
    format_type = args.format
    if format_type == "auto":
        extension = file_path.suffix.lower()
        if extension == ".csv":
            format_type = "csv"
        elif extension == ".json":
            format_type = "json"
        else:
            print(f"Error: Cannot auto-detect format for {extension} files.")
            print("Please specify --format explicitly.")
            sys.exit(1)
    
    # Import the data
    importer = DataImporter()
    
    if format_type == "csv":
        importer.import_csv(args.file)
    elif format_type == "json":
        importer.import_json(args.file)
    
    # Show summary if requested
    if args.summary:
        importer.show_summary()
    
    # Export if requested
    if args.export_json:
        importer.export_to_json(args.export_json)
    
    if args.export_csv:
        importer.export_to_csv(args.export_csv)


if __name__ == "__main__":
    main()
