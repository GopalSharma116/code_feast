"""Batch-level validations: checks that need to see more than one row at a
time, on top of the per-record dq_flags staging.py already computes
(missing mandatory field, unparseable date, 'NULL' literal,
last_flight_date before enrollment_date). Mirrors
sql/snowflake/06_data_validations.sql. Every check appends to one flat
ValidationIssue list, so a new rule is one more function, not a new report
shape.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .redemptions import FlatRedemption
from .staging import StagedMember

# Every sample source (the canonical flat file, AUS, USA, IND) only ever
# uses these three values. Not documented anywhere as the full domain, so
# anything else is flagged rather than silently accepted or rejected.
VALID_TIER_CODES = {"GLD", "SLV", "PLT"}

MIN_PLAUSIBLE_AGE = 0
MAX_PLAUSIBLE_AGE = 120


@dataclass
class ValidationIssue:
    rule: str
    member_id: Optional[str]
    detail: str


@dataclass
class ValidationReport:
    issues: List[ValidationIssue] = field(default_factory=list)

    def by_rule(self, rule: str) -> List[ValidationIssue]:
        return [i for i in self.issues if i.rule == rule]


def check_per_record_dq_flags(members: List[StagedMember]) -> List[ValidationIssue]:
    """Surfaces staging's own per-record dq_flags in the unified report,
    rather than duplicating the rules that produced them."""
    issues = []
    for m in members:
        for flag in m.dq_flags:
            issues.append(ValidationIssue(flag.split(":", 1)[0], m.member_id, flag))
    return issues


def check_member_id_uniqueness(members: List[StagedMember]) -> List[ValidationIssue]:
    counts: dict = {}
    for m in members:
        if m.member_id is not None:
            counts[m.member_id] = counts.get(m.member_id, 0) + 1
    return [
        ValidationIssue("duplicate_member_id", member_id, f"appears {count} times in batch")
        for member_id, count in counts.items()
        if count > 1
    ]


def check_tier_code_domain(members: List[StagedMember]) -> List[ValidationIssue]:
    return [
        ValidationIssue("invalid_tier_code", m.member_id, f"tier_code={m.tier_code!r}")
        for m in members
        if m.tier_code is not None and m.tier_code not in VALID_TIER_CODES
    ]


def check_plausible_age(members: List[StagedMember]) -> List[ValidationIssue]:
    return [
        ValidationIssue("implausible_age", m.member_id, f"age={m.age}")
        for m in members
        if m.age is not None and not (MIN_PLAUSIBLE_AGE <= m.age <= MAX_PLAUSIBLE_AGE)
    ]


def check_orphan_redemptions(redemptions: List[FlatRedemption]) -> List[ValidationIssue]:
    return [
        ValidationIssue("orphan_redemption", r.member_id, f"txn_id={r.txn_id}")
        for r in redemptions
        if r.is_orphan
    ]


MEMBER_BATCH_RULES = [
    check_per_record_dq_flags,
    check_member_id_uniqueness,
    check_tier_code_domain,
    check_plausible_age,
]


def validate_batch(
    members: List[StagedMember],
    redemptions: Optional[List[FlatRedemption]] = None,
) -> ValidationReport:
    issues: List[ValidationIssue] = []
    for rule in MEMBER_BATCH_RULES:
        issues.extend(rule(members))
    if redemptions is not None:
        issues.extend(check_orphan_redemptions(redemptions))
    return ValidationReport(issues=issues)
