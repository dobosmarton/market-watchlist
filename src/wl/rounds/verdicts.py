"""Gate a research round on its verifiers' verdicts.

The claims step writes ``claims/<slug>.json`` and the verifier agents ``verdicts/<slug>.json``. A
verifier judges each figure of a sampled claim; a claim takes the worst verdict of its figures
(``FIGURE_VERDICTS``, worst first), and figures the claims step judged (``checked``) need no
entry. The round stays open while a figure of a sampled claim has no verdict, a claim differs, a
page in the omission sweep has no ``omissions`` list, or a verdicts file does not parse.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from wl.rounds.source_classes import WEAK
from wl.rounds.values import is_list, is_mapping, items, mapping, mappings, text_or_none

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence
    from pathlib import Path

    from wl.rounds.values import Fields
    from wl.rounds.workspace import Round

type Verdict = Literal[
    "differs", "not_found", "weak_source", "unreachable", "uncited", "skipped", "confirmed"
]
FIGURE_VERDICTS: tuple[Verdict, ...] = (  # worst first
    "differs", "not_found", "weak_source", "unreachable", "uncited", "skipped", "confirmed",
)  # fmt: skip
DIFFERS: Verdict = "differs"
CONFIRMED: Verdict = "confirmed"
SKIPPED: Verdict = "skipped"
SETTLED = (CONFIRMED, SKIPPED)  # a claim or figure with these needs no work from the author
MISSING = "missing"
TEXT_CHARS = 300  # a claim's text is cut here in the report; its file has it whole
INDENT = "    "


@dataclass(frozen=True, slots=True)
class FigureVerdict:
    figure: str
    verdict: Verdict
    found: str
    url: str


@dataclass(frozen=True, slots=True)
class ClaimRow:
    id: str
    text: str
    sample: bool
    figures: tuple[str, ...]
    checked: tuple[FigureVerdict, ...] = ()  # figures the extractor judged
    verdict: str | None = None  # the store check's, written with the claims
    found: str = ""


@dataclass(frozen=True, slots=True)
class ClaimsFile:
    """A page's claims as the claims step wrote them."""

    slug: str
    sweep: bool
    judged: tuple[str, ...]
    review_source_url: str | None
    review_source_class: str | None
    claims: tuple[ClaimRow, ...]


@dataclass(frozen=True, slots=True)
class ClaimVerdict:
    id: str
    figures: tuple[FigureVerdict, ...]


@dataclass(frozen=True, slots=True)
class Omission:
    date: str
    what: str
    url: str


@dataclass(frozen=True, slots=True)
class VerdictsFile:
    """A page's verdicts as its verifier wrote them."""

    verdicts: tuple[ClaimVerdict, ...] = ()
    omissions: tuple[Omission, ...] | None = None  # None: the file gives no omissions list
    errors: tuple[str, ...] = ()
    missing: bool = False  # no verdicts file at all


@dataclass(frozen=True, slots=True)
class Judgement:
    """A claim with its figures' verdicts in the claims file's order, and those still missing."""

    claim: ClaimRow
    figures: tuple[FigureVerdict, ...]
    unjudged: tuple[str, ...]

    @property
    def verdict(self) -> str | None:
        """Return the store check's verdict, else the worst of the figures once all have one."""
        if self.claim.verdict:
            return self.claim.verdict
        if self.unjudged or not self.figures:
            return None
        return min((f.verdict for f in self.figures), key=FIGURE_VERDICTS.index)


@dataclass(frozen=True, slots=True)
class PageResult:
    slug: str
    sampled: int
    store: str | None  # the store check's verdict
    problems: tuple[str, ...]  # each claim that needs work, with its figures not confirmed
    omissions: tuple[Omission, ...]
    weak_checks: tuple[str, ...]  # checks judged in the round on a weak review source
    review_source_url: str | None
    notes: tuple[str, ...]
    failures: tuple[str, ...]  # why the page keeps the round open
    counts: Mapping[str, int]  # the sampled claims per verdict, and "missing"
    figure_counts: Mapping[str, int]  # the sampled claims' figures per verdict


@dataclass(frozen=True, slots=True)
class RoundVerdicts:
    pages: tuple[PageResult, ...]
    unknown: tuple[str, ...] = ()  # pages asked for that have no claims file

    @property
    def passed(self) -> bool:
        return not self.unknown and not any(page.failures for page in self.pages)

    def lines(self) -> list[str]:
        return [
            *(line for page in self.pages for line in report(page)),
            *(f"{slug:9} no claims file" for slug in self.unknown),
            total(self.pages),
        ]


def judge_round(round_: Round, slugs: Sequence[str] = ()) -> RoundVerdicts:
    """Judge every page of the round, or those named."""
    paths = {path.stem: path for path in sorted(round_.claims.glob("*.json"))}
    wanted = [slug for slug in paths if not slugs or slug in slugs]
    return RoundVerdicts(
        pages=tuple(
            judge(
                read_claims(json.loads(paths[slug].read_bytes())),
                load_verdicts(round_.verdicts / f"{slug}.json"),
            )
            for slug in wanted
        ),
        unknown=tuple(sorted(set(slugs) - paths.keys())),
    )


def load_verdicts(path: Path) -> VerdictsFile:
    """Read a verifier's file; a missing file or one that does not parse gives no verdicts."""
    if not path.exists():
        return read_verdicts(None)
    try:
        raw: object = json.loads(path.read_bytes())
    except json.JSONDecodeError as error:
        return VerdictsFile(errors=(f"verdicts file does not parse: {error}",))
    return read_verdicts(raw)


# ---------------------------------------------------------------- parsing
def read_claims(raw: object) -> ClaimsFile:
    """Read a claims file as the claims step writes it."""
    fields = mapping(raw)
    return ClaimsFile(
        slug=str(fields.get("slug")),
        sweep=fields.get("omission_sweep") is True,
        judged=tuple(str(check) for check in items(fields.get("judged_checks"))),
        review_source_url=text_or_none(fields.get("review_source_url")),
        review_source_class=text_or_none(fields.get("review_source_class")),
        claims=tuple(_claim_row(claim) for claim in mappings(fields.get("claims"))),
    )


def _claim_row(claim: Fields) -> ClaimRow:
    checked = [_figure_verdict(item) for item in items(claim.get("checked"))]
    return ClaimRow(
        id=str(claim.get("id")),
        text=str(claim.get("text")),
        sample=claim.get("sample") is True,
        figures=tuple(str(figure) for figure in items(claim.get("figures"))),
        checked=tuple(item for item in checked if isinstance(item, FigureVerdict)),
        verdict=text_or_none(claim.get("verdict")),
        found=text_or_none(claim.get("found")) or "",
    )


def read_verdicts(raw: object) -> VerdictsFile:
    """Read a verifier's file, keeping an error for each entry that is not well formed."""
    if raw is None:
        return VerdictsFile(missing=True)
    if not is_mapping(raw):
        return VerdictsFile(errors=("verdicts file: not a JSON object",))
    fields = mapping(raw)
    entries = [_claim_verdict(entry) for entry in items(fields.get("verdicts"))]
    omissions = [_omission(entry) for entry in items(fields.get("omissions"))]
    errors = [
        *(error for _, entry_errors in entries for error in entry_errors),
        *(item for item in omissions if isinstance(item, str)),
    ]
    return VerdictsFile(
        verdicts=tuple(verdict for verdict, _ in entries if verdict),
        omissions=(
            tuple(item for item in omissions if isinstance(item, Omission))
            if "omissions" in fields
            else None
        ),
        errors=tuple(f"verdicts file: {error}" for error in errors),
    )


def _claim_verdict(entry: object) -> tuple[ClaimVerdict | None, list[str]]:
    """Read one claim's entry: its well-formed figures, and an error for each other one."""
    fields = mapping(entry)
    claim_id = text_or_none(fields.get("id"))
    if claim_id is None:
        return None, [f"an entry has no id: {entry}"]
    if not is_list(fields.get("figures")):
        return None, [f"{claim_id} has no figures list"]
    read = [_figure_verdict(item, claim_id) for item in items(fields.get("figures"))]
    figures = tuple(item for item in read if isinstance(item, FigureVerdict))
    return ClaimVerdict(claim_id, figures), [item for item in read if isinstance(item, str)]


def _figure_verdict(item: object, claim_id: str = "") -> FigureVerdict | str:
    """Read one figure's verdict, or say what is wrong with it."""
    fields = mapping(item)
    name, given = text_or_none(fields.get("figure")), fields.get("verdict")
    if name is None:
        return f"{claim_id} has a figure entry without its figure: {item}"
    if not isinstance(given, str) or given not in FIGURE_VERDICTS:
        return f"{claim_id} {name} has verdict {given!r}, not one of {', '.join(FIGURE_VERDICTS)}"
    return FigureVerdict(
        figure=name,
        verdict=given,
        found=text_or_none(fields.get("found")) or "",
        url=text_or_none(fields.get("url")) or "",
    )


def _omission(entry: object) -> Omission | str:
    fields = mapping(entry)
    when, what, url = (text_or_none(fields.get(key)) for key in ("date", "what", "url"))
    if when is None or what is None or url is None:
        return f"an omission needs a date, what and url: {entry}"
    return Omission(when, what, url)


# ---------------------------------------------------------------- judging
def judge(page: ClaimsFile, given: VerdictsFile) -> PageResult:
    """Hold each claim's figures against their verdicts: the extractor's, then the verifier's."""
    by_id = {verdict.id: verdict for verdict in given.verdicts}
    judgements = [_judgement(claim, by_id.get(claim.id)) for claim in page.claims]
    sampled = [j for j in judgements if j.claim.sample]
    shown = [j for j in judgements if j.claim.sample or j.claim.verdict]
    return PageResult(
        slug=page.slug,
        sampled=len(sampled),
        store=next((claim.verdict for claim in page.claims if claim.verdict), None),
        problems=tuple(_problem(j) for j in shown if j.verdict not in SETTLED),
        omissions=given.omissions or (),
        weak_checks=page.judged if page.review_source_class == WEAK else (),
        review_source_url=page.review_source_url,
        notes=_notes(page, given),
        failures=(
            *(_unjudged(j) for j in sampled if j.verdict is None),
            *(f"{j.claim.id} differs" for j in judgements if j.verdict == DIFFERS),
            *given.errors,
            *(["the omission sweep is not reported"] if _sweep_missing(page, given) else []),
        ),
        counts=_count([j.verdict or MISSING for j in sampled], (*FIGURE_VERDICTS, MISSING)),
        figure_counts=_count([f.verdict for j in sampled for f in j.figures], FIGURE_VERDICTS),
    )


def _judgement(claim: ClaimRow, given: ClaimVerdict | None) -> Judgement:
    """Take each figure's verdict from the extractor's `checked`, else from the verifier."""
    if claim.verdict:  # the store check judges the claim as a whole
        return Judgement(claim, (), ())
    verdicts = {f.figure: f for f in given.figures} if given else {}
    verdicts |= {f.figure: f for f in claim.checked}
    return Judgement(
        claim,
        tuple(verdicts[figure] for figure in claim.figures if figure in verdicts),
        tuple(figure for figure in claim.figures if figure not in verdicts),
    )


def _unjudged(judgement: Judgement) -> str:
    claim_id = judgement.claim.id
    if not judgement.figures:
        return f"{claim_id} has no verdict"
    return f"{claim_id} has no verdict for {', '.join(judgement.unjudged)}"


def _notes(page: ClaimsFile, given: VerdictsFile) -> tuple[str, ...]:
    claims = {claim.id: claim for claim in page.claims}
    return (
        *(["no verdicts file"] if given.missing else []),
        *(f"verdict for {v.id}, which is no claim" for v in given.verdicts if v.id not in claims),
        *(
            f"{v.id} has no figure {f.figure!r}"
            for v in given.verdicts
            if v.id in claims
            for f in v.figures
            if f.figure not in claims[v.id].figures
        ),
    )


def _sweep_missing(page: ClaimsFile, given: VerdictsFile) -> bool:
    return page.sweep and given.omissions is None


def _problem(judgement: Judgement) -> str:
    """Return the claim's line, then a line for each figure that needs work."""
    claim = judgement.claim
    text = claim.text if len(claim.text) <= TEXT_CHARS else f"{claim.text[: TEXT_CHARS - 1]}…"
    head = f"{claim.id} {judgement.verdict or 'no verdict'}: {text}"
    if claim.verdict:
        return f"{head}\n{INDENT}  store: {claim.found}"
    lines = [
        f'{f.figure} {f.verdict}: "{f.found}" {f.url}'.rstrip()
        for f in judgement.figures
        if f.verdict not in SETTLED
    ]
    if judgement.figures:
        lines += [f"{figure}: no verdict" for figure in judgement.unjudged]
    return "\n".join([head, *(f"{INDENT}  {line}" for line in lines)])


def _count(verdicts: Sequence[str], names: Sequence[str]) -> dict[str, int]:
    return {name: verdicts.count(name) for name in names}


# ---------------------------------------------------------------- the report
def report(result: PageResult) -> list[str]:
    """Return the page's line, and an indented line for each thing the coordinator acts on."""
    counts = _nonzero(result.counts) or "none"
    lines = [f"{result.slug:9} sampled {result.sampled:3}: {counts}; store {result.store or '-'}"]
    lines += [f"{INDENT}{problem}" for problem in result.problems]
    lines += [f"{INDENT}omission {o.date}: {o.what} ({o.url})" for o in result.omissions]
    if result.weak_checks:
        checks = ", ".join(result.weak_checks)
        lines.append(f"{INDENT}judged on a weak source: {checks} ({result.review_source_url})")
    lines += [f"{INDENT}note: {note}" for note in result.notes]
    if result.failures:
        lines.append(f"{INDENT}keeps the round open: {'; '.join(result.failures)}")
    return lines


def _nonzero(counts: Mapping[str, int]) -> str:
    return ", ".join(f"{name} {count}" for name, count in counts.items() if count)


def total(results: Sequence[PageResult]) -> str:
    """Return the round's line: claims and figures by verdict, and whether the round passes."""
    claims: dict[str, int] = {
        name: sum(r.counts[name] for r in results) for name in (*FIGURE_VERDICTS, MISSING)
    }
    figures: dict[str, int] = {
        name: sum(r.figure_counts[name] for r in results) for name in FIGURE_VERDICTS
    }
    blocking = [result.slug for result in results if result.failures]
    return (
        f"pages {len(results)}, claims sampled {sum(r.sampled for r in results)}: "
        f"{_nonzero(claims) or 'none'}; figures: {_nonzero(figures) or 'none'}; "
        f"omissions {sum(len(r.omissions) for r in results)}; "
        f"store differs {sum(r.store == DIFFERS for r in results)}; "
        + (f"round open ({', '.join(blocking)})" if blocking else "round passes")
    )
