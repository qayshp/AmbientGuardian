"""Standalone private copies of a brief. No scripts, links to devices or image fields."""
from datetime import date
from html import escape
from pathlib import Path

from .brief import Review
from .report_store import _check, _read, _write


def save_copy(review, directory, *, plain=False):
    """Publish one private file outside Git and the managed report store.

    As with the snapshot store, use a trusted single-writer local directory
    with hard links. A retry can reuse an identical file but never replace it.
    """
    root = Path(directory)
    if not root.is_absolute() or type(review.morning) is not date:
        raise ValueError("Use an absolute private directory and a morning date")
    _check(root, folder=True)
    root = root.resolve(strict=True)
    for parent in (root, *root.parents):
        if (parent.name.lower().endswith(".reports") or (parent / ".git").exists()
                or (parent / ".guardian-mornings.json").exists()):
            raise ValueError("Choose a separate directory outside Git and managed reports")
    suffix = "txt" if plain else "html"
    target = root / f"morning-review-{review.morning.isoformat()}.{suffix}"
    data = (text(review) if plain else html(review)).encode("utf-8")
    if not target.exists():
        _write(target, data)
    if _read(target, len(data)) != data:
        raise ValueError("Different content already exists for this morning")
    return target


def _when(review):
    return review.morning.strftime("%A, %B %d, %Y").replace(" 0", " ")


def _route_times(review):
    return [m.times for m in review.moments if m.outcome == "match"]


def _title(moment):
    return {"match": "Possible visit", "overlap": "Overlapping detections",
            "unknown": "Missing checks", "pair": "Passage pair"}[moment.outcome]


def _talking_points(review):
    lines = [f"{_when(review)} · {review.headline}."]
    times = _route_times(review)
    if times:
        lines.append("Passage sightings · " + " / ".join(times) + ".")
    if review.counts and times and len(times) < review.counts[1]:
        lines.append(f"Only {len(times)} of {review.counts[1]} pairs fit this route.")
    if not review.counts or any(m.outcome == "unknown" for m in review.moments):
        lines.append(review.explanation)
    lines.append("Some activity may have gone unrecorded.")
    lines.append("These observations do not confirm where someone went, what they did or whether "
                 "they woke up.")
    return " ".join(lines)


def text(review: Review):
    """A plain copy for personal use. No automatic delivery."""
    quality = [" · ".join(row) for row in review.quality]
    if quality:
        quality.insert(0, "Room · Between readings · Usable person checks · Scene replies")
    heading = "Invented example" if review.synthetic else "Morning review"
    body = [f"AmbientGuardian · {heading}", _when(review), review.window, "", *quality, *review.warnings, "",
            review.headline, *_route_times(review), review.explanation]
    if review.changes:
        body.extend(["", "What changed", *review.changes])
    for moment in review.moments:
        body.extend(["", f"{moment.times} · {moment.gap} apart", moment.observation])
        body.extend(line for line in (moment.context, moment.note, moment.checks) if line)
    if review.extra:
        body.extend(["", "Other sequences outside the count", *review.extra])
    if review.rooms:
        body.extend(["", "Room · Person detections · Motion · Brighter · Dimmer"])
        body.extend(" · ".join(map(str, row)) for row in review.rooms)
    if review.scenes:
        body.extend(["", "Motion and light by room · New group after a gap over 5 minutes", *review.scenes])
    if review.history:
        body.extend(["", "Ending morning · Groups · Pairs · Route matches",
                     "A dash means no usable comparison. Sightings alone cannot rule out another route."])
        for label, counts, reason in review.history:
            result = " · ".join("—" if n is None else str(n) for n in counts) if counts else reason
            body.append(f"{label} · {result}")
    if review.measurements:
        body.extend(["", *review.detail_notes, "Room · Interval · Checks · Usable person results · Scene replies"])
        body.extend(" · ".join(map(str, row)) for row in review.measurements)
    body.extend(["", "Limits", *review.limits, "", "For an appointment", _talking_points(review)])
    return "\n".join(body) + "\n"


def _e(value):
    return escape(str(value))


def _table(headers, rows):
    head = "".join(f'<th scope="col">{_e(h)}</th>' for h in headers)
    body = []
    for row in rows:
        cells = "".join(f"<td>{_e(v)}</td>" for v in row[1:])
        body.append(f'<tr><th scope="row">{_e(row[0])}</th>{cells}</tr>')
    return f'<table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table>'


def _paragraphs(lines):
    return "".join(f"<p>{_e(line)}</p>" for line in lines if line)


def html(review: Review):
    """Standalone HTML with disclosure controls, print styles and no remote assets."""
    heading = "Invented example" if review.synthetic else "Private morning review"
    page = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width,initial-scale=1">',
            '<meta name="robots" content="noindex,nofollow">',
            """<meta http-equiv="Content-Security-Policy" content="default-src 'none'; """
            """style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">""",
            f'<title>Morning review · {_e(_when(review))}</title><style>{STYLE}</style></head>',
            f'<body><main id="top"><header><b>AmbientGuardian</b><span>{heading}</span></header>',
            f'<div class="date">{_e(_when(review))}</div><p class="window">{_e(review.window)}</p>',
            '<aside><b>What the cameras could check</b>']
    if review.quality:
        spans = {row[1] for row in review.quality}
        if len(spans) == 1:
            page.append(f'<p>{_e(next(iter(spans)))}</p>')
        rows = [(label if len(spans) == 1 else f"{label} · {span}", people, scene)
                for label, span, people, scene in review.quality]
        page.append(_table(("Room", "Person checks", "Scene replies"), rows))
    page.append(_paragraphs(review.warnings))
    if review.measurements:
        page.append('<details><summary>Checks by room and time</summary>')
        page.append(_paragraphs(review.detail_notes))
        page.append('<p>Person means the detector could answer yes or no. Scene means a reading for '
                    'motion or light reached the hub. These columns can overlap.</p>')
        page.append(_table(("Room and interval", "Total", "Person", "Scene"),
                           ((f"{name} · {span}", n, p, s) for name, span, n, p, s in review.measurements)))
        page.append('</details>')
    page.extend(['</aside><section class="lead">', f'<h1>{_e(review.headline)}</h1>'])
    for moment in review.moments:
        if moment.outcome == "match":
            page.append(f'<p class="lead-time"><b>{_e(moment.times)}</b><span>{_e(moment.gap)} apart</span></p>')
    page.append(f'<p>{_e(review.explanation)}</p>')
    if _route_times(review):
        page.append('<p class="hint">These are passage sightings. They cannot confirm a visit or its length.</p>')
    links = []
    if review.moments or review.extra:
        links.append('<a href="#moments">Review the times ↓</a>')
    if review.scenes:
        links.append('<a href="#scenes">Motion and light ↓</a>')
    if review.history:
        links.append('<a href="#history">Compare nights ↓</a>')
    links.append('<a href="#short">For an appointment ↓</a>')
    page.extend(['<nav>', *links, '</nav></section>'])
    if review.changes:
        page.extend(['<section><h2>What changed</h2>', _paragraphs(review.changes), '</section>'])
    if review.moments or review.extra:
        page.append('<section id="moments"><h2>Moments worth a look</h2>')
        for m in review.moments:
            page.append(f'<article><div class="row"><h3>{_e(m.times)}</h3>'
                        f'<span class="{_e(m.outcome)}">{_e(_title(m))}</span></div>')
            page.append(f'<p>{_e(m.scene)}</p><p><strong>{_e(m.gap)} apart.</strong> {_e(m.note)}</p>')
            if m.checks:
                page.append(f'<p class="hint">{_e(m.checks)}</p>')
            page.append('<details><summary>See the observations</summary>')
            page.extend([_paragraphs([m.observation, m.context]), '</details></article>'])
        if review.extra:
            page.extend(['<h3>Other sequences outside the count</h3>', _paragraphs(review.extra)])
        page.append('</section>')
    if review.rooms:
        page.extend(['<section id="scenes"><h2>Room activity</h2>',
                     '<p>Individual detections can repeat. Motion and light can change without a person.</p>',
                     _table(("Room", "Person", "Motion", "Brighter", "Dimmer"), review.rooms)])
        if review.scenes:
            page.append('<details><summary>Motion and light times by room</summary>')
            page.append('<p class="hint">A gap over five minutes starts a new group in each room. '
                        'This includes changes shown with the passage pairs.</p>')
            page.extend([_paragraphs(review.scenes), '</details>'])
        page.append('</section>')
    if review.history:
        page.append('<section id="history"><h2>Compare nights</h2>')
        page.append('<p>Dates show the ending morning. A dash means there was no usable comparison. '
                    'Sightings alone cannot rule out another route. Zero means no match in the records.</p>')
        def values(counts):
            return tuple("—" if item is None else item for item in (counts or (None, None, None)))
        rows = [(review.morning.strftime("%b %d, %Y"), *values(review.counts))]
        rows += [(label, *values(counts)) for label, counts, reason in review.history]
        page.append(_table(("Morning", "Groups", "Pairs", "Route matches"), rows))
        details = [f"{label} · {reason}" for label, counts, reason in review.history if reason]
        if details:
            page.extend(['<details><summary>Why some nights are missing</summary>',
                         _paragraphs(details), '</details>'])
        page.append('</section>')
    page.extend(['<section id="short"><h2>For an appointment</h2>', _paragraphs([_talking_points(review)]),
                 '<details><summary>How to read the result</summary>', _paragraphs(review.limits),
                 '</details></section>',
                 '<footer>Private copy · Stored separately from dashboard rotation. '
                 '<a href="#top">Back to top ↑</a></footer></main></body></html>'])
    return "".join(page)


STYLE = """
*{box-sizing:border-box}
:root{color-scheme:light;--paper:#fff;--ink:#142e35;--muted:#405e64;--green:#07604e;--line:#cededb;--mint:#e7f4ed}
body{margin:0;color:var(--ink);background:#f1f6f4;font:16px/1.48 "Segoe UI",system-ui,sans-serif;
font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
main{max-width:890px;margin:auto;padding:25px 30px 42px}
header,footer,nav,.row{display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:6px 18px}
header,footer,.hint,.window{font-size:14px;color:var(--muted)}
header b{font-size:16px;color:var(--green)}
header b:before{content:"";width:10px;height:10px;display:inline-block;border-radius:50%;background:var(--green);margin-right:8px}
.date{font-size:23px;font-weight:650;margin-top:22px;line-height:1.2}
aside{font-size:14px;color:#704217;background:#fff4df;border-left:4px solid #c37934;border-radius:0 9px 9px 0;padding:12px 16px;margin-top:16px}
aside summary{color:inherit}
aside table{background:var(--paper);color:var(--ink)}
section{border:1px solid var(--line);border-radius:14px;background:var(--paper);margin-top:16px;padding:21px 24px;scroll-margin-top:8px}
.lead{border-top:5px solid var(--green)}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(28px,5vw,40px);line-height:1.1;letter-spacing:-.035em}
h2{font-size:23px;letter-spacing:-.025em;line-height:1.2;margin-bottom:11px}
h3{font-size:17px}
p{margin-top:7px}
aside p{margin-top:4px}
.lead-time,.match{color:var(--green);background:var(--mint)}
.lead-time{display:flex;gap:2px 12px;flex-wrap:wrap;align-items:baseline;justify-content:space-between;
padding:10px 13px;border-radius:8px;margin:11px 0}
.lead-time span{font-size:14px}
a,summary{color:var(--green);text-underline-offset:3px}
nav{font-size:15px;justify-content:flex-start;margin-top:14px}
a:focus-visible,summary:focus-visible{outline:3px solid #1c63a6;outline-offset:2px}
article{border-top:1px solid var(--line);padding:15px 0 10px}
article span{color:var(--muted);background:#eff3f3;border-radius:5px;padding:3px 8px;font-weight:600;font-size:14px}
.unknown{color:#703f10;background:#fff3df}
details{margin-top:7px}
summary{cursor:pointer;font-size:15px;font-weight:600;padding:6px 0}
table{width:100%;border-collapse:collapse;font-size:15px;margin:12px 0 4px}
td,th{text-align:right;padding:9px 6px;border-bottom:1px solid var(--line)}
th:first-child{text-align:left}
th{font-weight:600}
thead{color:var(--muted);font-size:14px}
#history tbody tr:first-child{background:var(--mint)}
footer{margin-top:20px}
@media(max-width:590px){
 main{padding:14px 12px 30px}body{font-size:15px}
 .date{font-size:20px;margin-top:17px}header,.hint,.window,footer,aside{font-size:13px}
 section{padding:16px}aside{padding:9px 12px}h2{font-size:21px}
 nav{font-size:14px;gap:7px 16px}
 table,thead{font-size:13px}
 th,td{padding:8px 3px}th:first-child{max-width:115px}
}
@media(max-width:380px){
 table,thead{font-size:12px}th,td{padding:6px 2px}
 th:first-child{max-width:90px}
}
@media print{
 body{background:white;font-size:10.5pt}main{padding:0}section{padding:10px}
 nav,footer a,details:not([open]){display:none}
 article,aside,tr,h2,h3,.lead,#short{break-inside:avoid}
 h2,h3{break-after:avoid}
}
"""
