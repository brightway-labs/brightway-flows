"""`/reported`: what users of the list found, from registers of their own.

Three pages, and they exist only in an application started with a register
(`queries.reported_findings`).  Without one they are not found, and nothing on the
expectations pages mentions them.  Like `/expectations/`, none of them needs a
database: a register and the measurements it cites are files.
"""

from __future__ import annotations

from pathlib import Path

from flask import Blueprint, Response, abort, current_app, render_template, request

from brightway_flows.webapps.app.queries import expectations
from brightway_flows.webapps.app.queries import reported_findings as reported_queries

blueprint = Blueprint("reported", __name__, url_prefix="/reported")

#: Lines of a snapshot on one page.  A snapshot is a measurement, and some are
#: every row a count was taken over; nobody reads eighty thousand lines in a
#: browser, and the whole file is one link away.
SNAPSHOT_PAGE_LINES = 400


def _registers() -> reported_queries.Registers:
    return reported_queries.load_registers(current_app.config["CONSENSUS_REGISTERS"])


def _expectation_files() -> expectations.ExpectationFiles | None:
    """The checkout's expectations files, or none where it has no `expectations/`."""
    root = Path(current_app.config["CONSENSUS_EXPECTATIONS_PATH"])
    return expectations.load_files(root) if root.is_dir() else None


@blueprint.route("/")
def index():
    registers = _registers()
    if not registers:
        abort(404)
    query = request.args.get("q", "").strip()
    gap = request.args.get("needs", "").strip()
    needle = query.casefold()
    return render_template(
        "reported_findings.html",
        query=query,
        gap=gap,
        gaps=[(g.value, g.value) for g in reported_queries.Gap],
        registers=[
            (register, [
                finding for finding in register.findings
                if (not gap or gap in finding.evidence_needed)
                and needle in " ".join(
                    (finding.id, finding.title, finding.summary, finding.disposition, *finding.sources)
                ).casefold()
            ])
            for _, register in registers.registers
        ],
    )


@blueprint.route("/<finding_id>")
def detail(finding_id: str):
    registers = _registers()
    found = registers.finding(finding_id)
    if found is None:
        abort(404)
    register, finding = found
    files = _expectation_files()
    return render_template(
        "reported_finding.html",
        register=register,
        finding=finding,
        snapshots={s.id: s for s in register.snapshots},
        # A file the register names and `expectations/` does not have is shown
        # as named and unlinked: the register is somebody else's, and may be
        # ahead of this checkout.
        stated=[(name, files.get(name) if files else None) for name in finding.expectations],
        meanings=expectations.STATE_MEANINGS,
        gap_meanings=reported_queries.GAP_MEANINGS,
        history=sorted(finding.history, key=lambda event: event.on, reverse=True),
    )


@blueprint.route("/evidence/<snapshot_id>")
def snapshot(snapshot_id: str):
    found = _registers().snapshot(snapshot_id)
    if found is None:
        abort(404)
    path, record = found
    try:
        text = reported_queries.read_snapshot(path, record)
    except reported_queries.SnapshotChanged:
        # Not a 404: the file is there, and it is not the one that was cited.
        return render_template(
            "error.html",
            code=503,
            heading="This evidence has changed",
            explanation="The file no longer has the digest recorded when it was "
                        "cited, so it is not shown.",
        ), 503
    if request.args.get("download") == "1":
        return Response(text, mimetype="text/plain", headers={
            "Content-Disposition": f'attachment; filename="{record.filename}"',
            "X-Content-Type-Options": "nosniff",
        })
    lines = text.splitlines()
    first = max(1, min(request.args.get("line", 1, type=int), max(len(lines), 1)))
    return render_template(
        "reported_evidence.html",
        snapshot=record,
        lines=list(enumerate(lines[first - 1:first - 1 + SNAPSHOT_PAGE_LINES], first)),
        total=len(lines),
        first=first,
        size=SNAPSHOT_PAGE_LINES,
    )
