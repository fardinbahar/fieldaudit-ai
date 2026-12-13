"""Read-only feedback panel, isolated from the consultant's audit."""
import csv
from html import escape

import streamlit as st

from gemini_client import GeminiError
from places import PLACE_ID, PlacesError, fetch_place, recent_reviews
from review_analysis import FICTIONAL, analyze, analyze_fictional, read_surveys, related_reports
from standards import STANDARDS


def link(label, url):
    if url and url.startswith("https://"):
        st.html(f'<a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>')
    else:
        st.text(label)


def google_summary(data):
    text = data.get("text", {}).get("text")
    disclosure = data.get("disclosureText", {}).get("text")
    report = data.get("flagContentUri", "")
    reviews = data.get("reviewsUri", "")
    if not (text and disclosure and report.startswith("https://") and reviews.startswith("https://")):
        st.caption("A Google review summary with full attribution is unavailable.")
        return
    st.markdown("#### Review summary")
    st.text(text)
    st.text(disclosure)
    st.caption("Google’s AI summary may miss context or contain errors. It can cover reviews outside this sample and date range. "
               "To report content for legal removal, use Report summary.")
    with st.container(horizontal=True):
        link("About this summary", "https://support.google.com/local-listings/answer/9851099")
        link("Report summary", report)
        link("See reviews", reviews)


def show_reviews(place):
    recent = recent_reviews(place)
    with st.container(border=True):
        st.html('<div translate="no" style="font:500 16px Arial,sans-serif;color:#5f6368">Google Maps</div>')
        link(place["displayName"]["text"], place["googleMapsUri"])
        st.text(place["formattedAddress"])
        st.caption(f"Verified Place ID · {place['id']} · {len(recent)} recent out of {len(place.get('reviews', []))} returned")
        for provider in place.get("attributions", []):
            link(provider["provider"], provider.get("providerUri"))
        columns = st.columns(4)
        rating = place.get("rating")
        columns[0].metric("Overall rating", f"{rating:.1f} / 5" if rating is not None else "Unavailable")
        columns[1].metric("Total Google reviews", place.get("userRatingCount", "Unavailable"))
        columns[2].metric("API sample", len(place.get("reviews", [])))
        columns[3].metric("Recent in sample", len(recent))
        google_summary(place.get("reviewSummary") or {})
        st.markdown("#### Sample · Last three months")
        if not recent:
            st.info("No reviews in this sample were published within the last three months.")
        elif not any(r["rating"] <= 3 for _, r in recent):
            st.info("No ratings of 3 stars or below in the recent sample. Four- and five-star reviews may still mention problems.")
        if recent:
            st.caption("Read every rating for possible concerns. Star ratings alone do not establish sentiment.")
        for day, review in recent:
            st.divider()
            author = review["authorAttribution"]
            link(author["displayName"], author.get("uri"))
            rating = review["rating"]
            tag = " · Low rating" if rating <= 3 else ""
            st.write(f"{day:%b %d, %Y} · {rating:g}/5 stars{tag}")
            content = review.get("originalText") or review.get("text") or {}
            st.text(content.get("text") or "Rating only")
            if review.get("googleMapsUri"):
                link("View review on Google Maps", review["googleMapsUri"])
            else:
                link("View location on Google Maps", place["googleMapsUri"])


@st.fragment
def live_panel():
    if st.button("Load Google Maps reviews"):
        try:
            with st.spinner("Checking the club and retrieving reviews…"):
                place = fetch_place(st.session_state.get("verified_place_id", PLACE_ID))
                st.session_state.verified_place_id = place["id"]
                show_reviews(place)
        except PlacesError as error:
            st.warning(str(error))
        except (ValueError, TypeError, KeyError, AttributeError):
            st.warning("Google Places returned incomplete review details. Your audit is unaffected.")


def show_analysis(result, entries, rows, source):
    st.markdown(f"#### {source} · AI feedback summary")
    st.caption("A recurring theme requires two distinct comments about the same issue in this batch. "
               "A shared standard suggests a possible connection only. It cannot confirm the same event or establish a violation.")
    tones = {s.review_id: s.tone for s in result.sentiments}
    for repeated, title in [(True, "Recurring themes"), (False, "Individual complaints")]:
        st.markdown(f"**{title}**")
        themes = [p for p in result.patterns if (len(p.citations) >= 2) == repeated]
        if not themes:
            st.caption("No matching complaints with verified quotations in this batch.")
        for theme in themes:
            with st.container(border=True):
                st.text(theme.complaint)
                st.caption(f"{theme.category} · {len(theme.citations)} distinct comment(s)")
                for ref in theme.citations:
                    key = ref.review_id
                    st.text(f"{source} {key} · {entries[key]['rating']}/5 · {tones[key]} · “{ref.quote}”")
                matches = related_reports(theme.category, rows)
                if matches:
                    refs = ", ".join(f"#{n} ({visit})" for n, visit in matches)
                    st.text(f"Possible overlap · Same audit standard in approved demonstration reports {refs}.")
                else:
                    st.caption("No matching approved finding for this standard in the available records.")
    with st.expander("Sentiment by comment"):
        for key, tone in tones.items():
            st.text(f"{source} {key} · {entries[key]['rating']}/5 · {tone}")


def survey_panel(rows):
    st.markdown("#### Analyze direct customer feedback")
    st.caption("For your own anonymous survey responses only. Never upload Google reviews, copied summaries or personal information. "
               "Gemini receives recent text, ratings and the demonstration rules. No audit records are sent.")
    with st.expander("Upload a first-party survey CSV"):
        st.caption("Use date,rating,text columns with dates in YYYY-MM-DD format. Only the last three months are included. "
                   "Identical comments count once. Maximum 10 recent comments per batch.")
        file = st.file_uploader("Survey responses", type=["csv"], max_upload_size=1)
        if file is not None:
            try:
                entries = read_surveys(file.getvalue())
            except (csv.Error, UnicodeError):
                st.warning("Provide a UTF-8 CSV with correctly quoted fields.")
                return
            except ValueError as error:
                st.warning(str(error))
                return
            if not entries:
                st.info("No survey comments within the last three months.")
                return
            allowed = st.checkbox("These are direct, anonymous responses authorized for Gemini processing and contain no Google Maps content.")
            if st.button(f"Analyze {len(entries)} recent responses", disabled=not allowed) and allowed:
                try:
                    show_analysis(analyze(entries), entries, rows, "CSV row")
                except GeminiError as error:
                    st.warning(str(error))


def demo_panel(rows):
    with st.expander("Sentiment demo · Fictional reviews only"):
        st.caption("Synthetic examples illustrate mixed sentiment. Comparisons with demonstration reports are illustrative only.")
        for key, entry in FICTIONAL.items():
            st.text(f"Fictional {key} · {entry['rating']}/5 · {entry['text']}")
        if st.button("Analyze fictional reviews"):
            try:
                show_analysis(analyze_fictional(), FICTIONAL, rows, "Fictional")
            except GeminiError as error:
                st.warning(str(error))


def show_feedback(rows=()):
    st.divider()
    st.subheader("Customer Feedback")
    st.caption("Google Places returns up to five relevance-ranked reviews, not the complete history or necessarily the latest five. "
               "The three-month filter applies to individual reviews at every rating. Low rating means 3 stars or below.")
    st.caption("Google’s official AI summary can include older reviews. It cannot establish recent complaint counts. "
               "Google reviews are displayed for manual reading only and are never sent to Gemini. "
               "Keep feedback out of audit notes. It cannot change findings or severity.")
    live_panel()
    with st.expander("Compare manually with approved demonstration audits"):
        st.caption("This index uses only approved audit records. A similar subject does not confirm a customer complaint.")
        for category, rule in STANDARDS.items():
            matches = related_reports(category, rows)
            references = ", ".join(f"#{n} ({day})" for n, day in matches)
            st.text(f"{category} · {rule['rule']}")
            st.caption(references or "No matching approved finding.")
    st.divider()
    survey_panel(rows)
    demo_panel(rows)
