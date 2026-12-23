# This script gets executed on the build machine that builds your environment,
# but before the environment is created. That means you cannot depend on system
# packages that are not installed on the build machine, so keep it simple.
# Add any dependencies required for data setup in the section below.

# /// script
# requires-python = "==3.12.*"
# dependencies = []
# ///

import sys
from pathlib import Path


def main():
    scripts_dir = Path(__file__).resolve().parent / "scripts"
    sys.path.insert(0, str(scripts_dir))
    from prepare_serilog_data import main as prepare_serilog_data
    from prepare_swe_sharp_data import main as prepare_swe_sharp_data

    prepare_serilog_data()
    prepare_swe_sharp_data()


if __name__ == "__main__":
    main()
