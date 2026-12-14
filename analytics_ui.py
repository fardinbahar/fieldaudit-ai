"""Local analytics. Never sends data to a provider."""
from collections import Counter
import altair as alt
from html import escape

import streamlit as st

from actions import timeline
from reports import badge
from standards import PRIORITY

PALETTE = {"Critical": "#c23844", "High": "#ec792a", "Medium": "#e2b529", "Low": "#23916b"}


def risk_levels(items, categories, questions):
    levels = {}
    for name in categories:
        matches = [i["severity"] for i in items if i["category"] == name]
        levels[name] = min(matches, key=PRIORITY.index) if matches else (
            "Needs review" if name in questions else "No finding")
    return levels


def executive(items):
    st.markdown("#### AI executive summary")
    st.caption("Gemini-selected evidence and suggested actions, ordered by the demonstration standards.")
    if not items:
        st.write("No supported findings to prioritize. This does not certify compliance.")
        return
    cards = []
    for i, item in enumerate(sorted(items, key=lambda f: PRIORITY.index(f["severity"]))[:2]):
        quote = item.get("excerpt") or next(iter(item["evidence"].values()), "")
        label = "First priority" if not i else "Next priority"
        cards.append(f"""<div class="priority">{badge(item['severity'])} <b>{label} · {escape(item['category'])}</b>
        <div>“{escape(quote)}”</div><p>{escape(item['action'])} <b>{escape(item['deadline'])}</b></p></div>""")
    st.html('<div class="priorities">' + "".join(cards) + "</div>")


def dashboard(items, categories, questions=(), states=None):
    counts = Counter(i["severity"] for i in items)
    slices, legend, bars = [], [], []
    offset = 0
    for level in PRIORITY:
        count = counts[level]
        stop = offset + 100 * count / max(1, len(items))
        color = PALETTE[level]
        if count:
            slices.append(f"{color} {offset}% {stop}%")
        offset = stop
        legend.append(f'<div><i style="background:{color}"></i>{level}<b>{count}</b></div>')
    fill = "conic-gradient(" + ",".join(slices) + ")" if slices else "#e6eeea"
    for category, level in risk_levels(items, categories, questions).items():
        width = 100 - PRIORITY.index(level)*25 if level in PRIORITY else 0
        color = PALETTE.get(level, "#bccac6")
        bars.append(f"""<div class="riskline"><b>{escape(category)}</b>
        <div><div style="width:{width}%;background:{color}"></div></div><span>{level}</span></div>""")
    st.html(f"""<section class="graphs"><article><strong>Severity breakdown</strong>
    <div class="distribution"><div class="ring" style="background:{fill}"><div>{len(items)}
    <small>Findings</small></div></div><section>{''.join(legend)}</section></div></article>
    <article><strong>Category risk</strong>{''.join(bars)}</article></section>""")
    st.caption("Bar length shows the highest supported severity in each category. Unresolved questions are excluded from counts.")
    executive(items)
    timeline(items, states)


def historical(rows):
    st.subheader("Historical analytics")
    st.caption("Approved demonstration audits only. These records do not represent actual violations. Each approval is a separate report.")
    if len(rows) < 2:
        st.info("At least two approved reports for this location are needed to compare trends.")
        return
    series = []
    recurrence = Counter()
    for number, visit, items in rows:
        counts = Counter(i["severity"] for i in items)
        recurrence.update({i["category"] for i in items})
        series.append({"Visit": f"{visit} · #{number}", "Total": len(items),
                       "Critical": counts["Critical"], "High": counts["High"]})
    chart = (alt.Chart(alt.Data(values=series))
             .transform_fold(["Total", "Critical", "High"], as_=["Series", "Findings"])
             .mark_line(point=True, strokeWidth=3)
             .encode(x=alt.X("Visit:N", sort=[x["Visit"] for x in series], axis=alt.Axis(labelAngle=-25, labelOverlap=True, title=None, labelFontSize=12)),
                     y=alt.Y("Findings:Q", axis=alt.Axis(tickMinStep=1), scale=alt.Scale(zero=True)),
                     color=alt.Color("Series:N", scale=alt.Scale(domain=["Total", "Critical", "High"],
                                      range=["#116b53", PALETTE["Critical"], PALETTE["High"]]),
                                     legend=alt.Legend(orient="top", title=None)),
                     strokeDash=alt.StrokeDash("Series:N", legend=None),
                     tooltip=["Visit:N", "Total:Q", "Critical:Q", "High:Q"])
             .properties(height=210))
    st.altair_chart(chart, width="stretch")
    with st.expander("View trend data"):
        st.dataframe(series, hide_index=True)
    st.markdown("#### Recurring categories")
    for category, count in recurrence.most_common():
        if count >= 2:
            st.text(f"{category} · {count} of {len(rows)} reports")
            st.progress(count / len(rows))
    if max(recurrence.values(), default=0) < 2:
        st.caption("No category appears in multiple reports.")
