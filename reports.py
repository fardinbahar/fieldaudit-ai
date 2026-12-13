"""Shared presentation for draft findings, historical reports and printable downloads."""
from datetime import datetime, timedelta
from html import escape


from standards import PRIORITY, STANDARDS, ZONE

COLORS = {
    "Critical": ("#fee2e2", "#a10d20"),
    "High": ("#ffdfba", "#933600"),
    "Medium": ("#ffed95", "#684c00"),
    "Low": ("#d7f5df", "#116239"),
}


def build_findings(audit, draft):
    items = []
    for name, sources in draft.findings.items():
        rule = STANDARDS[name]
        due = audit.audit_date + timedelta(days=rule["days"])
        items.append(dict(category=name, evidence=sources, severity=rule["severity"],
                          standard=rule["rule"], action=rule["action"], due_date=due.isoformat(),
                          gap=rule["gap"], reason=rule["reason"], excerpt=draft.excerpts.get(name),
                          initial_step=rule.get("initial_step"),
                          deadline=f"{rule['timing']} · {due:%b %d, %Y}",
                          response=audit.answers[name].response))
    return sorted(items, key=lambda item: PRIORITY.index(item["severity"]))


def local_time(timestamp):
    return datetime.fromisoformat(timestamp).astimezone(ZONE).strftime("%b %d, %Y · %I:%M:%S %p %Z")


def badge(level, suffix=""):
    bg, fg = COLORS[level]
    return (f'<span style="display:inline-block;background:{bg};color:{fg};padding:4px 12px;'
            f'border-radius:16px;font-weight:600;font-size:14px">{level}{suffix}</span>')


def summary(items, unanswered, approved):
    status = "Approved" if approved else "Awaiting approval"
    counts = "".join(badge(level, f" · {sum(i['severity'] == level for i in items)}") for level in PRIORITY)
    return f"""<section style="padding:18px;background:#f2f6f4;border-radius:14px">
    <div style="display:flex;gap:16px;flex-wrap:wrap;justify-content:space-between">
    <b>Total findings · {len(items)}</b><span>Unanswered questions · {unanswered}</span>
    <b>{status}</b></div><div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap">{counts}</div></section>"""


def field(label, value):
    return f'<div style="margin-top:9px;white-space:pre-wrap;overflow-wrap:anywhere"><b>{escape(label)}</b> · {escape(value)}</div>'


def explanation(item, observation, replies, approval):
    level = item["severity"]
    excerpt = item.get("excerpt") or next(iter(item["evidence"].values()), "")
    # Legacy snapshots did not include a rationale. Only reuse a matching rule.
    rule = STANDARDS.get(item["category"], {})
    if rule.get("rule") != item["standard"] or rule.get("severity") != level:
        rule = {}
    gap = item.get("gap") or rule.get("gap") or "The quoted condition was identified as inconsistent with the recorded standard."
    reason = item.get("reason") or rule.get("reason") or "The original audit used this category’s demonstration priority."
    rows = [field("Original observation", observation or "None provided"),
            field("Applicable standard", item["standard"]), field("Matched evidence", excerpt),
            field("Evidence assessment", gap), field("Severity policy · " + level, reason)]
    for reply in replies:
        rows.extend([field("Clarification", reply["question"]), field("Response", reply["answer"])])
    rows.append(field("Consultant approval", approval))
    return "<details><summary>Why this finding was generated</summary>" + "".join(rows) + "</details>"


def finding_html(item, observation="", replies=(), approval="Awaiting approval"):

    evidence = "".join(field(k, v) for k, v in item["evidence"].items())
    return (f'<article style="break-inside:avoid;border:1px solid #d6e4df;border-radius:14px;padding:18px;margin:12px 0">'
            f'{badge(item["severity"])} <strong>{escape(item["category"])}</strong>'
            + field("Applicable demonstration standard", item["standard"])
            + field("Original response", item["response"]) + evidence
            + field("Suggested action", item["action"]) + field("Suggested deadline", item["deadline"])
            + explanation(item, observation, replies, approval) + "</article>")


def report_html(record, number):
    items = record["findings"]
    body = [f"<h2>Approved field audit #{number}</h2>", field("Location", record["location"]),
            field("Address", record["address"]), field("Visit", record["audit_date"]),
            field("Approved by", record["consultant"]), field("Approved at", local_time(record["approved_at"])),
            "<h3>Assessment summary</h3>", summary(items, 0, True)]
    for item in items:
        name = item["category"]
        body.append(finding_html(item, record["answers"][name]["observations"],
                                 record["clarifications"].get(name, []),
                                 f"Approved by {record['consultant']} · {local_time(record['approved_at'])}"))
    if not items:
        body.append("<p>No supported findings. This does not certify compliance.</p>")
    body.append("<h3>Consultant record</h3>")
    for name, answer in record["answers"].items():
        body.append(field(name, answer["response"]))
        if answer["observations"]:
            body.append(field("Observation", answer["observations"]))
        for reply in record["clarifications"].get(name, []):
            if reply.get("heading"):
                body.append(field(reply["heading"], reply["explanation"]))
            body.extend([field("Question", reply["question"]), field("Answer", reply["answer"])])
    if record["photo_description"]:
        body.append(field("Written photo description", record["photo_description"]))
    return '<section style="color:#173931;line-height:1.55">' + "".join(body) + "</section>"


