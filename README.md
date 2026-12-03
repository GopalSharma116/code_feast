# SkyPoints Member Data Pipeline

Data engineering assessment: land, stage, split by country, and validate SkyPoints
loyalty-program member data and redemption transactions.

## What this is

The brief describes one canonical daily feed (a self-describing pipe-delimited member
file, plus a JSON redemption feed) that needs to be landed, staged with two derived
columns (`Age`, `Stale_Member`), split into one target table per country with
"latest record wins" deduplication, and validated. Alongside that spec, three sample
files (`AUS.xlsx`, `USA.xlsx`, `IND.xlsx`) turned out to be three independently-shaped
legacy extracts, each with its own real data-quality issues, that also have to reach
the pipeline before any of the above can run on them. The design below treats that
heterogeneity as the actual problem, not as noise to clean up before "the real work"
starts.

## Architecture

```
per-country legacy sources          canonical daily feeds
 AUS.xlsx / USA.xlsx / IND.xlsx      flat file (pipe-delimited) + JSON redemptions
        │                                    │
        ▼                                    ▼
 source adapters (Python)           loaded as-is, no parsing
 map each schema -> canonical                │
 raw columns; tag source country;            │
 assign collision-safe member_id             │
        └───────────────┬────────────────────┘
                         ▼
            RAW.MEMBER_LANDING   (all-STRING, schema-on-read, + provenance)
            RAW.REDEMPTION_LANDING (VARIANT, + provenance)
                         │  parse/cast, derive Age & Stale_Member, DQ-flag
                         ▼
            STAGING.MEMBERS   +   STAGING.REDEMPTIONS_FLAT (FLATTEN)
                         │  latest-record-wins split per member_id, incl. country moves
                         ▼
            TARGET.TABLE_<COUNTRY>        (one per country, created on demand)
            TARGET.MEMBER_COUNTRY_INDEX   (member_id -> country, for redemption joins)
                         │
                         ▼
                 VALIDATION.DQ_LOG
```

**Why source adapters, not one flexible raw table.** `AUS.xlsx`, `USA.xlsx` and
`IND.xlsx` each use different column names, different date encodings, and small
sequential IDs that collide across files (`1`, `2`, `3` in every one of them). A
per-source adapter (`src/codefeast/adapters/{aus,usa,ind}.py`) maps each schema onto
the same canonical raw columns, tags `source_country`, and assigns a collision-safe
`member_id` as `"<COUNTRY>-<raw_id>"`. This is a documented compatibility shim for
these three legacy extracts specifically; the official flat-file feed's `Member_Id`
is assumed globally unique and passes through unchanged.

**Why raw/landing stores everything as a string.** Ingestion must never fail because
one row has a bad date. Every column in `RAW.MEMBER_LANDING` is a plain string
(schema-on-read), plus provenance columns (`source_file`, `source_system`,
`source_line_number`, `ingested_at`, `row_error`). Type casting, date parsing, and
validation all happen one layer later, in staging.

**Why "latest record wins" is modelled as applying a batch to persisted state, not
recomputing from scratch.** A member can appear in today's batch under a different
country than last time — the row must be removed from the country table it's
leaving as well as inserted into the one it's joining, which only makes sense
against *persisted* target tables from the previous run. `src/codefeast/split.py`'s
`apply_batch(batch, state)` takes the prior run's `SplitState` and returns the new
one; `sql/snowflake/04_split_latest_wins.sql`'s stored procedure does the same thing
as a `MERGE` + `DELETE` against tables that already exist. Within one batch, ties
(same `ingested_at`) are broken by the most recent `Last_Flight_Date`; a row older
than what's already persisted never overwrites the newer state.

**Why redemptions join through an index instead of fanning out across every country
table.** `TARGET.MEMBER_COUNTRY_INDEX (member_id -> country)` is maintained by the
same split step, so a redemption row does one lookup to find which country table to
join against, instead of a join against every `TABLE_<country>` in turn. A
`member_id` absent from the index is a genuine orphan transaction — the sample feed
includes one on purpose (`member_id: "999999"`) to exercise this.

**Why both Snowflake SQL and a tested Python package.** Snowflake SQL (DDL, `MERGE`,
stored procedures, `LATERAL FLATTEN`) is the literal deliverable the brief asks for,
and lives under `sql/snowflake/`. Alongside it, `src/codefeast/` is a fully
independent, pytest-verified Python implementation of the same business rules —
adapters, date parsing, Age/Stale_Member, the latest-wins split, redemption
flattening, validation. These are **two expressions of the same logic, not one
executing the other**: the Python side exists so the solution is actually runnable
and tested, not just inert SQL text, and the Snowflake SQL has not been executed
against a live Snowflake account (no account was available) — it is reviewed for
correctness and consistency but unverified against a real warehouse. Snowflake-only
features (`VARIANT`, stored procedures, `EXECUTE IMMEDIATE`) also don't map 1:1 onto
anything a local demo could run, which is the other reason the SQL stays SQL rather
than being executed through some translation layer.

## Documented assumptions

These are places where the sample data was genuinely ambiguous or inconsistent, and
a specific reading was picked and tested rather than silently guessed:

- **Canonical `DOB` is DDMMYYYY, not YYYYMMDD.** The flat-file sample value
  `03051985` only parses as a valid date one way: 03-May-1985. A YYYYMMDD reading
  would need `0305` as a plausible year.
- **`USA.xlsx` encodes dates as a bare integer with no separators and no fixed
  width.** Day is always zero-padded to 2 digits; month drops its leading zero
  below 10 — so the same value is 7 digits for a single-digit month and 8 digits for
  a two-digit one (`6152022` = 15-Jun-2022, `12282021` = 28-Dec-2021). Confirmed
  unambiguous in the sample: reading `6152022` as month=61 is invalid, so
  month=6/day=15 is the only valid parse, and the same split is applied to every
  other 7-digit value. See `src/codefeast/dates.py::parse_usa_compact`.
- **Legacy per-country `member_id`s collide and are not globally unique.** Resolved
  by prefixing with source country (`AUS-1`, `USA-1`, `IND-1`), not by assuming the
  three files share an ID space.
- **The `'NULL'` string literal is a null, not a value** — one `AUS.xlsx` row uses
  it in place of an empty DOB cell; `dates.py` treats it (and `None`/`N/A`/`NA`) as
  null before attempting any parse, rather than failing the whole row.
- **An invalid date (`'2021-13-13'`, month 13) is a DQ flag, not a pipeline
  failure.** The row is still staged with `enrollment_date = NULL` and
  `dq_flags = ['invalid_date:...', 'missing_enrollment_date']`; it fails `is_valid`
  because Enrollment Date is one of the three truly mandatory fields.
- **Only Member Name, Member ID, and Enrollment Date are mandatory.** Per the
  brief's own File-Position table — every other field (Tier, Agent, State, Country,
  Post Code, DOB, Active, Last Flight Date) is optional, so a missing value there is
  a DQ flag, never an `is_valid = FALSE`.
- **`USA.xlsx` never supplies DOB.** Age can never be derived for a USA-legacy
  member; staging reports this as `dob_unavailable_for_source` rather than treating
  a missing DOB the same way it would for a source that could have had one.
- **Redemptions are batched as one JSON array per member, per daily feed** — the
  sample file's own shape (`[{member_id, feed_date, redemptions: [...]}]`), not a
  one-file-per-transaction or one-file-per-day-of-all-transactions convention.
- **Tier codes are assumed to be `GLD` / `SLV` / `PLT`** — the only three values any
  sample source (flat file, AUS, USA, IND) ever uses. Not documented anywhere as the
  full domain, so `validate.py` flags anything else rather than silently accepting
  or rejecting it.

## Repo layout

```
data/
  raw_sources/            AUS.xlsx, USA.xlsx, IND.xlsx (as provided)
  flatfile/                sample_feed_20240115.txt, sample_feed_20250601.txt
  redemptions/              sample_redemptions_20240115.json
sql/snowflake/
  01_raw_landing.sql               RAW.MEMBER_LANDING, RAW.REDEMPTION_LANDING
  02_staging.sql                   STAGING.MEMBERS (Age, Stale_Member, dq_flags)
  03_target_country_tables.sql     TABLE_TEMPLATE, SP_ENSURE_COUNTRY_TABLE
  04_split_latest_wins.sql         latest-wins MERGE + cross-country cleanup
  05_redemptions_flatten.sql       LATERAL FLATTEN + member-country join
  06_data_validations.sql          uniqueness, tier domain, age bounds, orphans
src/codefeast/
  dates.py                  shared messy-date parser
  raw_record.py              RawMemberRecord (canonical raw/landing row)
  adapters/                  aus.py, usa.py, ind.py, canonical_flatfile.py
  staging.py                  type casting, Age/Stale_Member, per-record dq_flags
  split.py                    latest-wins split, incl. cross-country moves
  redemptions.py               JSON flatten + member-country join
  validate.py                  batch-level checks (uniqueness, tier domain, etc.)
tests/                       one test file per module above
demo/run_demo.py              runs the whole pipeline against the sample data
```

## Running it

```bash
python -m venv .venv
.venv\Scripts\activate        # or: source .venv/bin/activate
pip install -r requirements.txt
pytest -q                     # 40 tests
python demo/run_demo.py       # full pipeline against the real sample data
```

The demo lands all four sample sources, stages them, applies two successive daily
batches to show a member (Elena, `223457`) moving from `TABLE_USA` to `TABLE_AU`
between the 2024-01-15 and 2025-06-01 feeds, joins the sample redemption feed back
to member country (including the deliberate orphan transaction for member
`999999`), and prints the full validation report — including the real `'NULL'`
literal and invalid `2021-13-13` date found in `AUS.xlsx`.

## AI usage notes

Built with Claude Code (Sonnet 5), used as follows:

- The PDF brief and its referenced attachments were read directly, including
  opening and inspecting the actual `.xlsx` sample files cell-by-cell to find the
  real data-quality issues documented above, rather than assuming a shape for them.
- Architecture and the assumptions above were worked out and reviewed with Claude in
  plan mode before any code was written, then implemented incrementally — each
  commit in this repo's history is one working stage (raw landing, staging, split,
  redemptions, validation, demo), with `pytest` green at every stage.
- Every non-obvious parsing or business-rule decision (DOB format, the USA date
  encoding, `member_id` collisions, which fields are truly mandatory, the tier-code
  domain) was deliberately decided and documented rather than silently guessed, and
  is covered by a test against the real sample data where one exists.
- The Snowflake SQL was authored by Claude and reviewed for correctness, but — as
  stated above — has not been run against a live Snowflake account.
