"""Reported findings: what a user of the list found, kept in a register of their own.

This list hears about an error when somebody writes an expectations file into
`expectations/`, and a good deal happens before that.  A consumer matching one
source list against this list finds rows that reach a new flow although another
list already publishes the substance; whether that is this list's error, the
consumer's, or a question nobody has asked yet takes evidence to settle, and
most such findings end as "ours to fix" and never become an issue here at all.

So they are not kept here.  A **register** is a JSON file the consumer owns --
in their repository, beside the measurements it cites -- and an application
started with its path shows its findings under `/reported/`.  This
repository ships none, and an application started without one has no such
pages.  What a register may say about this list is deliberately little: which
issues a finding was raised as, and which expectations files state what it
expects.  Whether that holds is then read from those files, never restated.

Evidence is either a link or a **snapshot**: a file beside the register whose
SHA-256 the register records.  The digest is checked every time the snapshot is
read, because a measurement that can change after it was cited is not evidence.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import ConfigDict, StringConstraints, TypeAdapter

#: The version of the register's own format, checked where the file is read.
REGISTER_SCHEMA_VERSION = 1

#: Where a register's snapshots are: a directory of this name beside it.
SNAPSHOT_DIRECTORY = "sources"

Identifier = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]*$")]
Digest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
#: A bare file name, so a register cannot name a file outside its own directory.
Filename = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$")]
#: HTTPS only: these are rendered as links on a public page.
Link = Annotated[str, StringConstraints(pattern=r"^https://[^\s@]+$")]


class Gap(StrEnum):
    """What a finding still lacks before anybody could accept it.

    A closed list, so that "evidence needed" can be filtered and counted, and
    so that a register cannot quietly invent an eighth kind of doubt.  A finding
    with none listed has not been declared complete: it has not been assessed.
    """

    SOURCE_TRACE = "source-trace"
    SCOPE = "scope"
    SCIENTIFIC_BASIS = "scientific-basis"
    REPRODUCTION = "reproduction"
    ATTRIBUTION = "attribution"
    REVIEW = "review"
    CONFLICT = "conflict"


#: Each gap as the question it leaves open.
GAP_MEANINGS: dict[Gap, str] = {
    Gap.SOURCE_TRACE: "Which row of which file does the expectation rest on?",
    Gap.SCOPE: "Which releases, compartments and regions does it hold for?",
    Gap.SCIENTIFIC_BASIS: "What says the corrected value is the right one?",
    Gap.REPRODUCTION: "Can the measurement be run again from pinned inputs?",
    Gap.ATTRIBUTION: "Who made the mapping, and who checked it?",
    Gap.REVIEW: "Has somebody other than the reporter read it?",
    Gap.CONFLICT: "Two sources disagree, and neither has been ruled out.",
}


class RegisterError(ValueError):
    """A register that contradicts itself.  It raises; it is never half-shown."""


class _Strict:
    """A misspelled key is an error, not a field that silently went missing."""

    __pydantic_config__ = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class Evidence(_Strict):
    """One thing a finding rests on: a link, or a snapshot by its identifier."""

    label: str
    url: Link | None = None
    snapshot: Identifier | None = None
    note: str = ""


@dataclass(frozen=True)
class Snapshot(_Strict):
    """A file beside the register, and the digest it had when it was cited."""

    id: Identifier
    title: str
    filename: Filename
    sha256: Digest
    #: What the snapshot was measured on -- a release, a revision, a run.
    measured_on: str
    origin_url: Link | None = None


@dataclass(frozen=True)
class Event(_Strict):
    """One dated step in a finding's history: reported, corrected, withdrawn."""

    on: date
    what: str
    by: str | None = None
    url: Link | None = None


@dataclass(frozen=True)
class ReportedFinding(_Strict):
    id: Identifier
    title: str
    #: What was found, in a sentence or two.
    summary: str
    #: The measurement behind it: which rows, on which release, how many.
    detail: str
    #: The source lists it concerns, as the reporter names them.
    sources: tuple[str, ...]
    #: Who found it.  `null` where that was not recorded -- it is then shown as
    #: not recorded, never filled in from whoever committed the code.
    reported_by: str | None
    reported_on: date
    #: Whose it is to act on, in the reporter's words: "Ours to fix", "A policy
    #: question on both sides", "Nothing to raise".
    disposition: str
    evidence: tuple[Evidence, ...]
    #: Issues of this repository the finding was raised as, or is covered by.
    issues: tuple[int, ...] = ()
    #: Expectations files that state its expectation, without the `.json`.
    expectations: tuple[Identifier, ...] = ()
    #: What the reporter means to do next, where they have said.
    next_step: str = ""
    #: Pages of `docs/findings/` that describe the kind of error this is one
    #: of, as the documentation addresses them: `findings/units`.
    kinds: tuple[str, ...] = ()
    evidence_needed: tuple[Gap, ...] = ()
    #: Why the finding no longer stands, where it does not.  A withdrawn
    #: finding stays in the register with its history: that a reading was
    #: tried and given up is worth more to the next reader than its absence.
    withdrawn: str = ""
    history: tuple[Event, ...] = ()

    @property
    def raised(self) -> bool:
        """Whether anything in this repository answers for it yet."""
        return bool(self.issues or self.expectations)


@dataclass(frozen=True)
class Register(_Strict):
    schema_version: int
    #: Who the register belongs to and what it covers, as the page heading.
    title: str
    findings: tuple[ReportedFinding, ...]
    snapshots: tuple[Snapshot, ...] = ()


@dataclass(frozen=True)
class Registers:
    """Every register an application was started with, read and cross-checked."""

    registers: tuple[tuple[Path, Register], ...] = ()

    def __bool__(self) -> bool:
        return bool(self.registers)

    @property
    def findings(self) -> list[tuple[Register, ReportedFinding]]:
        return [(register, finding) for _, register in self.registers for finding in register.findings]

    def finding(self, finding_id: str) -> tuple[Register, ReportedFinding] | None:
        return next((pair for pair in self.findings if pair[1].id == finding_id), None)

    def describing(self, kind_slug: str) -> list[ReportedFinding]:
        """The reported findings that name one page of `docs/findings/` as their kind."""
        return [finding for _, finding in self.findings if kind_slug in finding.kinds]

    def citing(self, expectation_file_id: str) -> list[ReportedFinding]:
        """The reported findings that name one expectations file as their expectation."""
        return [finding for _, finding in self.findings if expectation_file_id in finding.expectations]

    def snapshot(self, snapshot_id: str) -> tuple[Path, Snapshot] | None:
        """A snapshot and the path of its file, by identifier."""
        for path, register in self.registers:
            for snapshot in register.snapshots:
                if snapshot.id == snapshot_id:
                    return path.parent / SNAPSHOT_DIRECTORY / snapshot.filename, snapshot
        return None


def load_registers(paths: tuple[Path, ...]) -> Registers:
    """Read *paths*, and refuse a set whose identifiers collide.

    A finding's identifier is its address, across every register the application
    shows, so two registers may not both have an `examplium-ion`.
    """
    registers = tuple((path, _load_register(path)) for path in paths)
    for kind, identifiers in (
        ("finding", [finding.id for _, register in registers for finding in register.findings]),
        ("snapshot", [s.id for _, register in registers for s in register.snapshots]),
    ):
        repeated = sorted({i for i in identifiers if identifiers.count(i) > 1})
        if repeated:
            raise RegisterError(f"{kind} identifier used twice: {', '.join(repeated)}")
    return Registers(registers)


def _load_register(path: Path) -> Register:
    register = TypeAdapter(Register).validate_json(path.read_bytes())
    if register.schema_version != REGISTER_SCHEMA_VERSION:
        raise RegisterError(
            f"{path} has schema_version {register.schema_version}, "
            f"this application reads {REGISTER_SCHEMA_VERSION}"
        )
    known = {snapshot.id for snapshot in register.snapshots}
    for finding in register.findings:
        if not finding.evidence:
            raise RegisterError(f"{path}: {finding.id} cites no evidence")
        for evidence in finding.evidence:
            if (evidence.url is None) == (evidence.snapshot is None):
                raise RegisterError(
                    f"{path}: {finding.id}: {evidence.label!r} needs a url or a "
                    "snapshot, and not both"
                )
            if evidence.snapshot is not None and evidence.snapshot not in known:
                raise RegisterError(
                    f"{path}: {finding.id} cites snapshot {evidence.snapshot!r}, "
                    "which the register does not list"
                )
    return register


class SnapshotChanged(RegisterError):
    """A snapshot's bytes no longer have the digest the register recorded."""


def read_snapshot(path: Path, snapshot: Snapshot) -> str:
    """The snapshot's text, once its digest has been checked against the register."""
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != snapshot.sha256:
        raise SnapshotChanged(
            f"{snapshot.filename} no longer matches the digest recorded for it"
        )
    return raw.decode("utf-8")
