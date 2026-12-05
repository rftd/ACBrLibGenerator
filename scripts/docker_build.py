#!/usr/bin/env python3
"""Build a local image from the same pinned configuration used in Actions."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from acbrlibgenerator.bootstrap import read_toolchain, resolve_git_ref

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--tag", default="acbrlibgenerator:local")
parser.add_argument("--target", choices=["base", "builder"], default="builder")
args = parser.parse_args()
cfg = read_toolchain(ROOT / "config/toolchain.json")
ref = resolve_git_ref(cfg["installers_repository"], cfg["installers_ref"])
subprocess.run(["docker", "build", "--file", str(ROOT / "docker/Dockerfile"), "--target", args.target,
                "--build-arg", f"INSTALLERS_REPOSITORY={cfg['installers_repository']}",
                "--build-arg", f"INSTALLERS_REF={ref}", "--tag", args.tag, str(ROOT)], check=True)
