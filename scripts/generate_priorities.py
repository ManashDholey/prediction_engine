"""Generate the persisted daily sales priority list."""

import argparse
import json
from datetime import date

from platform_core.database import engine
from services.priority_config import PriorityConfig
from services.priority_data import utc_now
from services.priority_generation import generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--as-of-date", type=date.fromisoformat, default=utc_now().date()
    )
    day = parser.parse_args().as_of_date
    if day.year < 1900 or day > utc_now().date():
        parser.error("--as-of-date must be between 1900-01-01 and today in UTC")
    print(json.dumps(generate(engine(), day, PriorityConfig.from_environment())))


if __name__ == "__main__":
    main()
