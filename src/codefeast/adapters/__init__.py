"""Per-source adapters that map a raw member feed onto the canonical
raw/landing column set (see sql/snowflake/01_raw_landing.sql). An adapter's
job is structural mapping only -- column names, member_id collision-safety,
stringifying dates -- never cleansing or validation. That happens in staging.
"""
from .canonical_flatfile import parse_flatfile
from .aus import parse_aus
from .usa import parse_usa
from .ind import parse_ind

__all__ = ["parse_flatfile", "parse_aus", "parse_usa", "parse_ind"]
