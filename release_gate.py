"""release_gate.py — the checks that run on the RENDERED PDF and fail the build.

A fixed template is checkable by eye. A composed one is not: it assembles
per-account text, numbers and links that nobody reads before they are printed.
Every check here exists because something already went out wrong.

WHY THE PDF AND NOT THE DATABASE. v_us_english_violations scans six database
tables and no rendered document. It reported zero while a Brief was full of UK
spellings, because the spellings were in composed prose that never lands in a
scanned table. The rendered PDF is the last place the truth is still checkable
and the only place all of it is together.

THESE FAIL THE BUILD. They do not report afterwards. A Brief that trips one of
them is not mailed, because the alternative is a prospect holding it.

WHAT THIS CANNOT DO YET, AND SAYS SO. QR codes are checked by their PAYLOAD —
the string the package was built from — not by decoding the printed pixels.
Pixel decoding needs pyzbar and the zbar system library in the image; until
that lands, a QR that renders corrupt would pass. The payload check still
catches the two failures that actually happened: a QR pointing at the wrong
organization, and one carrying ?c=.
"""
import re

# LAW 7 — US English everywhere, prospect-facing and internal alike. Proper
# nouns and fixed brand marks are the only exception, so the patterns below are
# word-bounded and lowercase-matched.
UK_SPELLINGS = [
    "organisation", "organisations", "programme", "programmes", "realise", "realised",
    "labour", "whilst", "amongst", "colour", "colours", "behaviour", "modelled",
    "authorised", "recognise", "recognised", "optimise", "optimised", "analyse",
    "analysed", "categorise", "categorised", "prioritise", "prioritised",
    "minimise", "minimised", "maximise", "maximised", "licence", "catalogue",
    "fulfilment", "enrolment", "defence", "offence", "judgement", "centre",
    "finance director",
]

# A capitalized word that names a street, road or county ("Centre St",
# "Centre County"). Proper nouns are exempt from LAW 7; only this shape is.
PLACE_NAME = re.compile(
    r"\b[A-Z][a-z]+(?=\s+(?:St|Street|Ave|Avenue|Rd|Road|Blvd|Boulevard|Dr|Drive|Pl|Place|"
    r"Sq|Square|Ct|Court|Way|Ln|Lane|Pkwy|Parkway|Hwy|Highway|County)\b)")

# LAW 8 — banned vocabulary in customer-facing copy. "savings" is banned as a
# noun; the verbs save/saves/saved are fine, so the pattern is deliberately
# narrow. "not a pitch" and every variant is banned outright.
BANNED = [
    (r"\bpitch(?:es|ing|ed)?\b", "pitch"),
    (r"\bsavings?\b(?!\s+account)", "savings"),
]

# SETTLED #257 (amends LAW 30.4) — NEVER NAME A STARTING CATEGORY OR SET.
# ERA works every line it can size at once and the client decides each one.
# A Brief that says "start with uniforms" or "four categories to open first"
# caps a multi-project engagement at one line before the first call. This
# shipped repeatedly because LAW 30.4 carried "start with uniforms" as its
# example. Mirrors public.v_starting_set_violations; keep the two in step.
STARTING_SET = [
    (r"\bstart here\b", "start here"),
    (r"\b(?:we|i) (?:would|'d|will|recommend|suggest)\s+(?:start|begin|open)(?:ing)?\b", "we would start"),
    (r"\b(?:recommend|suggest)(?:ed|s)?\s+(?:starting|beginning|opening)\b", "recommend starting"),
    (r"\bwhere (?:we|i) (?:would|'d) (?:start|begin)\b", "where we would start"),
    (r"\b(?:start|begin|open)(?:ing)?\s+(?:with|on)\s+(?:the\s+|your\s+)?"
     r"(?:uniform|laundry|linen|fleet|parcel|freight|insurance|telecom|payroll|office|waste|energy|"
     r"utilit|janitorial|cleaning|technology|food|print|packag|supply|supplies|travel|marketing|"
     r"benefit|banking|merchant|facilit|maintenance)", "start with a named category"),
    (r"\b(?:open|start|review|tackle)(?:ed)?\s+first\b", "open first"),
    (r"\b(?:one|two|three|four|five|six|a single|\d+)\s+(?:categor(?:y|ies)|lines?|contracts?|agreements?)"
     r"\s+(?:to\s+)?(?:start|open|begin|first)", "n to start"),
    (r"\b(?:open|review|start)\s+(?:the\s+)?(?:one|two|three|four|five|six|\d+)\s+categor", "open the n categories"),
    (r"\b(?:one|a single)\s+(?:contract|agreement)\s+to\s+(?:start|begin)", "one contract to start"),
    (r"\bif (?:we|i) were choosing\b", "if we were choosing"),
]

# THE ONE EXEMPTION LAW 8 GRANTS, AND THE GATE DID NOT HONOUR IT.
#
# LAW 8, verbatim: '"Opportunity" for prospect estimates. "Savings" only for
# realized results in case studies.'
#
# The bound package carries an ERA case study - North Texas Food Bank, One
# Community Health - which reports DELIVERED results and quotes named people at
# the client. "Total annual savings realized · $200,500" is exactly what the law
# permits, and rewording a quotation attributed to Ann Dunlap would put words in
# her mouth.
#
# Scanning the whole composed PDF as one string made that legal page indistinguishable
# from a prospect estimate, so the gate would have blocked the package for
# obeying the law. Pages whose text carries these markers are checked for
# everything EXCEPT the savings term.
CASE_STUDY_MARKERS = (
    "case study",
    "total annual savings realized",
    "the client", "the challenge", "the solution", "the result",
)


def _is_case_study_page(page_text):
    """A page is a case study only if it announces itself as one. Deliberately
    narrow: the exemption must never leak onto a page carrying a PROSPECT
    estimate, which is the whole point of the ban."""
    low = (page_text or "").lower()
    return sum(1 for m in CASE_STUDY_MARKERS if m in low) >= 2

# A token the composer failed to resolve. A literal {A[...]} in print is an
# automatic no-print.
UNRESOLVED_TOKEN = re.compile(r"\{[A-Za-z]?\[[^\]]*\]\}|\{\{[^}]*\}\}|\{[A-Z_]{3,}\}")

# A number that stopped mid-render. The category table printed "$4,789," where
# "$4.79M" belonged, and the change column printed a sign with no number. Both
# were invisible to every check that existed.
# A sentence may end on a full figure ("on $25,303,506."), so a trailing period
# is not a truncation. The failure that shipped was a trailing comma.
TRUNCATED_MONEY = re.compile(r"\$\s?[\d,]*,\s*(?=$|[^\d])", re.M)
NAKED_SIGN = re.compile(r"(?<![\w$])[+−-]\s*(?=$|[^\d.\s])", re.M)
# A spaced ASCII hyphen between two words is punctuation, not a sign:
# "Vice President - Finance", "CFO - Ochsner Rush Health". On 2026-12-07 four
# shelf packages failed the gate on recipient titles like these while every
# figure on the page was complete. Only that shape is exempt: "+" and the
# minus sign "−" between words still fail ("Change + against last year").
WORD_DASH = re.compile(r"(?<=\w)[ \t]+-[ \t]+(?=[A-Za-z])")
TRUNCATED_PCT = re.compile(r"\d[.,]\s*%")


class ReleaseFailure(Exception):
    """Raised with every failing check, so one run reports all of them."""

    def __init__(self, failures):
        self.failures = failures
        super().__init__("release gate failed:\n  - " + "\n  - ".join(failures))


def pdf_text(path):
    """All text in the document, and the per-page list. pypdf is already a
    dependency, so this adds nothing to the image."""
    from pypdf import PdfReader
    pages = []
    for page in PdfReader(path).pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            pages.append("")
    return "\n".join(pages), pages


def check(rendered_pdf, identity, frozen_plan=None, qr_payloads=(), priority_count=None,
          line_items=None, declared_absent=()):
    """Run every release check. Returns the list of failures; raises nothing.

    identity      the ONE identity object off the frozen plan
    frozen_plan   the plan the render was authorized by (for the page count)
    qr_payloads   every string a QR in this package was generated from
    priority_count  how many priority modules the executive summary claims
    line_items    account_financials.line_items, for the LAW 26 completeness check
    declared_absent  filed labels deliberately named-but-not-modeled
    """
    failures = []
    text, pages = pdf_text(rendered_pdf)
    low = text.lower()

    # 1 — unresolved template tokens
    for m in set(UNRESOLVED_TOKEN.findall(text)):
        failures.append(f"unresolved template token in print: {m!r}")

    # 2 — UK spellings in the RENDERED text, which is where they hid
    # A street or county name is a proper noun, not a spelling: "225 Centre St"
    # is a Boston address. Those are removed before the check; prose is not.
    low_spelling = PLACE_NAME.sub(" ", text).lower()
    for w in UK_SPELLINGS:
        if re.search(r"\b" + re.escape(w) + r"\b", low_spelling):
            failures.append(f"UK spelling in rendered text: {w!r} (LAW 7)")

    # 3 — banned vocabulary, page by page so the case-study exemption can apply
    #     to the page that earns it and nowhere else.
    for pattern, label in BANNED:
        for i, ptxt in enumerate(pages, 1):
            plow = (ptxt or "").lower()
            if not re.search(pattern, plow):
                continue
            if label == "savings" and _is_case_study_page(plow):
                continue          # LAW 8 permits it for realized results
            failures.append(
                f"banned vocabulary in rendered text: {label!r} on page {i} (LAW 8)")
            break

    # 4 — QR payloads. Checked as strings, not pixels; see the module docstring.
    sub = (identity or {}).get("portal_subdomain")
    for p in qr_payloads or ():
        if "?c=" in p:
            failures.append(f"QR carries an access code, which no printed surface may: {p}")
        if sub and sub not in p:
            failures.append(f"QR does not point at this account's portal ({sub}): {p}")
        if not sub:
            failures.append("QR present but the identity has no portal subdomain")

    # 5 — ONE organization identity, on every page and every link. This is the
    # check that would have caught the contamination: a package carrying another
    # organization's cover, letter, closing and portal URL.
    failures.extend(_identity_failures(text, pages, identity))
    # LAW 26 runs only when the caller supplies the filing, so existing callers
    # are unaffected - but worker.py MUST pass it for a package.
    if line_items is not None:
        failures.extend(_completeness_failures(text, line_items, declared_absent))

    # 6 — every currency and percentage renders complete
    for m in set(TRUNCATED_MONEY.findall(text)):
        failures.append(f"currency stopped mid-render: {m.strip()!r}")
    for m in set(TRUNCATED_PCT.findall(text)):
        failures.append(f"percentage stopped mid-render: {m.strip()!r}")
    if NAKED_SIGN.search(WORD_DASH.sub(" ", text)):
        failures.append("a change column printed a sign with no number after it")

    # 7 — the executive summary's priority count reconciles with what rendered
    if priority_count is not None:
        claimed = _claimed_priority_count(text)
        if claimed is not None and claimed != priority_count:
            failures.append(
                f"executive summary claims {claimed} priorities; {priority_count} modules rendered")

    # 8 — the page count matches the plan that authorized the render
    if frozen_plan:
        planned = frozen_plan.get("page_count") or frozen_plan.get("pages")
        if planned and int(planned) != len(pages):
            failures.append(f"page count {len(pages)} does not match the frozen plan ({planned})")

    # 9 — settled #257: no starting category or starting set, anywhere in print
    flat = re.sub(r"\s+", " ", low)
    for pattern, label in STARTING_SET:
        m = re.search(pattern, flat)
        if m:
            ctx = flat[max(0, m.start() - 30): m.end() + 30].strip()
            failures.append(f"names a starting category or set ({label}): ...{ctx}... (settled #257)")

    return failures


# ── LAW 26. COMPLETENESS. ───────────────────────────────────────────────────
# Compensation, depreciation, interest, grants and taxes are NOT indirect and are
# excluded by rule. Everything else on a Form 990 Part IX IS indirect spend that
# ERA works, and it must appear in the Report - modelled, or named and explicitly
# not modelled. Never silently dropped.
#
# This exists because the Goodwill EOR printed a $4.4M-$12.5M opportunity while
# $36.4M of the filer's own indirect lines - Occupancy $24.4M among them - never
# reached the page, purely because our mapping table did not recognise the label.
# THE LIMITS OF OUR MAPPING ARE OUR PROBLEM AND MUST NOT REACH THE READER AS A
# SMALLER OPPORTUNITY.
NOT_INDIRECT = re.compile(
    r"salaries|wages|payroll|pension|compensation|employee benefit|"
    r"depreciation|depletion|amortization|interest|^grants|taxes",
    re.I)


def indirect_lines(line_items):
    """Every filed line that is indirect spend. Input is account_financials.line_items."""
    out = []
    for x in (line_items or []):
        label = str(x.get("label") or "")
        amount = float(x.get("amount") or 0)
        if amount <= 0 or NOT_INDIRECT.search(label):
            continue
        out.append((label, amount))
    return out


def _completeness_failures(text, line_items, declared_absent=()):
    """RAISE if a filed indirect line reached neither the page nor the exclusion list.

    A line counts as present if its amount appears in the rendered text in any of
    the forms the Report uses - $24,376,137 / $24.4M / $24,376K - or if its label
    was explicitly declared as named-but-not-modeled by the caller.
    """
    if not line_items:
        return ["completeness: no line items supplied; cannot verify LAW 26"]
    lowered = text.lower()
    declared = {d.strip().lower() for d in declared_absent}
    out = []
    for label, amount in indirect_lines(line_items):
        if label.strip().lower() in declared:
            continue
        forms = {
            f"{amount:,.0f}",
            f"{amount/1e6:.1f}m", f"{amount/1e6:.2f}m",
            f"{round(amount/1000):,}k",
        }
        if not any(f in lowered for f in forms):
            out.append(
                f"LAW 26: filed indirect line {label!r} (${amount:,.0f}) appears "
                f"nowhere in the Report and was not declared as excluded")
    return out


def _identity_failures(text, pages, identity):
    """The organization on the page and the account the package was built for
    must agree — on every page, and in every link."""
    out = []
    identity = identity or {}
    name = (identity.get("short_name") or identity.get("legal_name") or "").strip()
    sub = (identity.get("portal_subdomain") or "").strip()
    if not name:
        return ["identity has no organization name to check the render against"]

    # The name has to appear somewhere. A package that never names the
    # organization it is for is not this organization's package.
    if name.lower() not in text.lower():
        out.append(f"the organization this package is for ({name}) appears nowhere in the render")

    # Every portal path printed anywhere must be this account's. A second
    # subdomain in the document means two organizations are in one package.
    printed_subs = set(re.findall(r"portal\.wpp-us\.com/([A-Za-z0-9-]+)", text))
    printed_subs.discard("p")  # /p/<code> is the permanent alias, not a subdomain
    foreign = {s for s in printed_subs if sub and s.lower() != sub.lower()}
    if foreign:
        out.append(
            f"another organization's portal path is printed in this package: {sorted(foreign)} "
            f"(this account is {sub or 'unset'})")
    if sub and printed_subs and sub.lower() not in {s.lower() for s in printed_subs}:
        out.append(f"this account's portal path ({sub}) is printed nowhere, but others are")
    return out


def _claimed_priority_count(text):
    m = re.search(r"\b(\w+)\s+priorit(?:y|ies)\b", text, re.I)
    if not m:
        return None
    word = m.group(1).lower()
    words = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10}
    if word.isdigit():
        return int(word)
    return words.get(word)


def enforce(rendered_pdf, identity, **kw):
    """Run the gate and RAISE on any failure. This is the call site that turns
    the checks into a gate rather than a report."""
    failures = check(rendered_pdf, identity, **kw)
    if failures:
        raise ReleaseFailure(failures)
    return True
