import re
from collections import defaultdict
from datetime import date
from math import isfinite
from statistics import median, quantiles

from .models import (
    COUNTRY_CURRENCY, Evidence, Frequency, Insight, MarketBrief, Outlook,
    Posting, Recommendations, RunNotes, Salary,
)


SKILL_NAMES = {
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL", "sql": "SQL",
    "python": "Python", "powerbi": "Power BI", "power bi": "Power BI",
    "ms excel": "Excel", "microsoft excel": "Excel", "excel": "Excel",
    "aws": "AWS", "amazon web services": "AWS", "js": "JavaScript",
    "javascript": "JavaScript", "nodejs": "Node.js", "node.js": "Node.js",
    "c++": "C++", "c#": "C#", "tableau": "Tableau", "autocad": "AutoCAD",
    "solidworks": "SolidWorks", "fea": "FEA", "gd&t": "GD&T",
}
PERIOD_MULTIPLIERS = {"year": 1, "month": 12, "week": 52, "hour": 2080}


def verified_skills(posting: Posting, candidates: list[str]) -> list[str]:
    evidence = f"{posting.title} {posting.description}".casefold()
    skills = set()
    for candidate in candidates:
        key = " ".join(candidate.casefold().split())
        if not key or len(key) > 60:
            continue
        if re.search(r"(?<![\w+#])" + re.escape(key) + r"(?![\w+#])", evidence):
            skills.add(SKILL_NAMES.get(key, key))
    return sorted(skills, key=str.casefold)


def confidence(count: int, coverage: float = 1.0):
    if count >= 25 and coverage >= 0.50:
        return "High"
    if count >= 10 and coverage >= 0.20:
        return "Medium"
    return "Low"


def salary_midpoint(posting: Posting, currency: str) -> float | None:
    if posting.salary_predicted or posting.currency != currency or posting.period not in PERIOD_MULTIPLIERS:
        return None
    values = [value for value in (posting.salary_min, posting.salary_max)
              if value is not None and isfinite(value) and value > 0]
    if not values or (len(values) == 2 and values[0] > values[1]):
        return None
    return round((sum(values) / len(values)) * PERIOD_MULTIPLIERS[posting.period], 2)


def frequencies(groups: dict[str, list[str]], labels: dict[str, str], limit: int = 5) -> list[Frequency]:
    ordered = sorted(groups.items(), key=lambda item: (-len(item[1]), item[0]))
    return [Frequency(name=labels[key], count=len(ids), evidence_ids=ids) for key, ids in ordered[:limit]]


def make_brief(state, mode: str) -> MarketBrief:
    request = state["intake"]
    plan = state.get("plan")
    postings = state.get("postings", [])
    classifications = state.get("classifications", {})
    today = date.fromisoformat(state["as_of"])
    currency = request.currency or COUNTRY_CURRENCY.get(request.country, "")
    native = COUNTRY_CURRENCY.get(request.country, "")
    expected_pay_currency = currency == native
    assumptions = [
        *request.assumptions, *state.get("warnings", []),
        "Demand counts unique relevant ads in the collected sample. Provider totals are per query and may overlap.",
        "Advertiser names can include staffing agencies. Job ads provide no direct measure of available candidates.",
        "Salary uses disclosed comparable pay, taking the midpoint of each range or the single amount shown. "
        "Explicit hourly rates annualize at 2,080 hours. No foreign-exchange conversion is applied.",
        "Skill counts rely on the text present in the available snippets.",
    ]
    if currency and not expected_pay_currency:
        assumptions.append(f"Requested currency {currency} differs from source currency {native}. "
                           f"Comparable pay requires a posting explicitly denominated in {currency}.")
    employers, skills = defaultdict(list), defaultdict(list)
    employer_labels, skill_labels = {}, {}
    evidence, dates, recent = [], [], []
    pay_ids, pay = [], []
    disclosed = 0
    for posting in postings:
        item = classifications.get(posting.id)
        if not item or not item.relevant:
            continue
        employer = " ".join(re.findall(r"\w+", posting.employer.casefold()))
        if employer and employer not in {"unknown", "confidential", "company not disclosed", "undisclosed"}:
            employer_labels.setdefault(employer, posting.employer)
            employers[employer].append(posting.id)
        for skill in item.skills:
            key = skill.casefold()
            skill_labels.setdefault(key, skill)
            skills[key].append(posting.id)
        try:
            age = (today - date.fromisoformat(posting.created[:10])).days
            if age >= 0:
                dates.append(posting.id)
                if age <= 30:
                    recent.append(posting.id)
        except ValueError:
            pass
        discloses_pay = not posting.salary_predicted and any(
            value is not None and isfinite(value) and value > 0 for value in (posting.salary_min, posting.salary_max)
        )
        disclosed += int(discloses_pay)
        annual = salary_midpoint(posting, currency)
        if annual is not None:
            pay_ids.append(posting.id)
            pay.append(annual)
        evidence.append(Evidence(
            id=posting.id, title=posting.title, employer=posting.employer, location=posting.location,
            posted=posting.created, url=posting.url, skills=item.skills, discloses_pay=discloses_pay,
            annual_salary_midpoint=annual,
        ))
    total = len(evidence)
    salary = None
    if len(pay) >= 3:
        p25, _, p75 = quantiles(pay, n=4, method="inclusive")
        salary = Salary(currency=currency, median=round(median(pay)), p25=round(p25), p75=round(p75))
    pay_coverage = len(pay) / total if total else 0
    disclosure = disclosed / total if total else None
    leading_employers = frequencies(employers, employer_labels)
    leading_skills = frequencies(skills, skill_labels)
    top_skill = leading_skills[0] if leading_skills else None
    limited = not plan or total < plan.minimum or state.get("stop_fetching", False)
    if plan and total < plan.minimum:
        assumptions.append(f"The sample fell below the {plan.minimum}-posting evidence floor after "
                           f"{state['broadenings']} broadenings.")
    if mode == "demo":
        assumptions.insert(0, "Offline demo with synthetic postings. These figures are illustrative.")

    if len(recent) >= 50 and len(employers) >= 15:
        outlook = Outlook(rating="Hard to fill",
                          reason=f"{len(recent)} recent ads and {len(employers)} named employers suggest strong competition for applicants.")
    elif total >= 25 and len(dates) >= 20 and len(recent) <= 5:
        outlook = Outlook(rating="Favourable", reason=f"Only {len(recent)} of {len(dates)} dated ads are recent, suggesting lower observed competition.")
    else:
        reason = (f"{len(recent)} recent ads indicate some employer demand, with limited visibility into candidate supply."
                  if len(recent) >= 10 else "Working assumption because the available evidence cannot establish hiring difficulty.")
        outlook = Outlook(rating="Competitive", reason=reason)

    demand = f"Found {total} unique relevant ads. {len(recent)} of {len(dates)} dated ads were posted in the last 30 days."
    if leading_employers:
        demand += f" The most frequent advertiser was {leading_employers[0].name} ({leading_employers[0].count})."
    pay_finding = f"{disclosed} of {total} relevant ads disclosed pay"
    pay_finding += f" ({disclosure:.0%}). " if disclosure is not None else ". "
    if salary:
        pay_finding += (f"Among {len(pay)} comparable ads, median pay was {currency} {salary.median:,} per year. "
                        f"The middle 50% was {salary.p25:,} to {salary.p75:,}.")
    else:
        pay_finding += f"{len(pay)} comparable ads were available. A band requires at least three."
    skill_finding = (f"{top_skill.name} led the observed skills, appearing in {top_skill.count} of {total} relevant ads."
                     if top_skill else "The available snippets did not support a ranked skill list.")
    label = f"{request.role} in {request.location}" if plan else "The requested market"
    summary = f"{label} returned {total} relevant postings in the collected sample."
    if not plan:
        summary = "The request still needs clarification. No job ads were collected."
    elif limited:
        summary += " Treat the findings as directional because collection was limited."
    else:
        summary += f" {len(recent)} dated ads were recent, and the hiring outlook is {outlook.rating.lower()}."
    insights = [
        Insight(dimension="Demand", finding=demand, confidence=confidence(total),
                posting_count=total, evidence_ids=[item.id for item in evidence]),
        Insight(dimension="Compensation", finding=pay_finding, confidence=confidence(len(pay), pay_coverage),
                posting_count=len(pay), evidence_ids=pay_ids),
        Insight(dimension="Skills", finding=skill_finding,
                confidence=confidence(top_skill.count, top_skill.count / total) if top_skill else "Low",
                posting_count=top_skill.count if top_skill else 0, evidence_ids=top_skill.evidence_ids if top_skill else []),
    ]
    return MarketBrief(
        role=request.role, location=request.location, summary=summary, insights=insights,
        recommendations=Recommendations(
            job_title=request.role if plan else "", salary_band=salary,
            top_skills=[item.name for item in leading_skills[:3]],
        ),
        outlook=outlook,
        run_notes=RunNotes(
            mode=mode, status="needs_clarification" if not plan else ("limited" if limited else "complete"),
            as_of=state["as_of"], clarification=state.get("clarification", []),
            unresolved_questions=request.questions if not plan else [], plan=plan,
            searches=state.get("searches", []), broadenings=state.get("broadenings", 0),
            unique_postings_reviewed=len(postings), relevant_postings=total, assumptions=assumptions,
        ),
        top_employers=leading_employers, top_skills=leading_skills, recent_30_days=len(recent),
        date_known_count=len(dates), pay_disclosure_rate=round(disclosure, 4) if disclosure is not None else None,
        evidence=evidence,
    )


def markdown(brief: MarketBrief) -> str:
    def safe(text: str) -> str:
        return re.sub(r"([\\`*_{}\[\]<>|])", r"\\\1", " ".join(text.split()))

    notes = brief.run_notes
    title = f"{brief.role} · {brief.location}" if brief.role and brief.location else "Talent market brief"
    lines = [f"# {safe(title)}", ""]
    if notes.mode == "demo":
        lines.extend(["> Offline demo · synthetic data", ""])
    else:
        lines.extend(["Data source [The Adzuna API](https://www.adzuna.com/)", ""])
    lines.extend([safe(brief.summary), "", "## Insights", ""])
    for item in brief.insights:
        lines.append(f"- **{item.dimension} · {item.confidence} confidence · {item.posting_count} supporting ads.** {safe(item.finding)}")
    lines.extend(["", "## Recommendations", ""])
    rec = brief.recommendations
    lines.append(f"- Job title — {safe(rec.job_title) if rec.job_title else 'Pending clarification'}")
    band = rec.salary_band
    lines.append(f"- Salary band — {band.currency} {band.p25:,} to {band.p75:,} per year" if band else "- Salary band — insufficient comparable pay data")
    lines.append(f"- Lead with — {', '.join(map(safe, rec.top_skills)) or 'insufficient evidence'}")
    lines.extend(["", "## Hiring outlook", "", f"**{brief.outlook.rating}.** {safe(brief.outlook.reason)}",
                  "", "## Run notes", "", f"- As of {notes.as_of} · {notes.unique_postings_reviewed} unique ads reviewed · "
                  f"{notes.relevant_postings} relevant · {notes.broadenings} broadenings · {notes.status.replace('_', ' ')}"])
    if notes.plan:
        lines.append(f"- Planned titles — {', '.join(map(safe, notes.plan.titles))} · "
                     f"{safe(notes.plan.location)} · {notes.plan.days}-day starting window · target {notes.plan.target} ads")
    for item in notes.clarification:
        lines.extend(f"- Asked — {safe(question)}" for question in item.questions)
        lines.append(f"- Answer — {safe(item.answer) or 'No answer provided'}")
    lines.extend(f"- Still needed — {safe(question)}" for question in notes.unresolved_questions)
    if not notes.clarification and not notes.unresolved_questions:
        lines.append("- No clarification was needed.")
    lines.extend(f"- {safe(assumption)}" for assumption in notes.assumptions)
    for label, items in (("Top advertisers", brief.top_employers), ("Top skills", brief.top_skills)):
        if items:
            lines.extend(["", f"## {label}", ""])
            lines.extend(f"- {safe(item.name)} · {item.count} ads" for item in items)
    if brief.evidence:
        lines.extend(["", "## Evidence", "", "The JSON export contains listing IDs and source links, "
                      "per-insight evidence IDs, and the full query log."])
    return "\n".join(lines) + "\n"
