"""Restore original bytes in a disposable Actions source checkout."""
import argparse
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acbrlibgenerator.sources import materialize

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('sources', type=Path)
parser.add_argument('commit')
args = parser.parse_args()
materialize(args.sources, args.commit)
