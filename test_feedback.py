"""Fictional fixtures only. No network or saved Google reviews."""
from datetime import date, datetime
from unittest import TestCase
from unittest.mock import patch

from app_test_utils import signed_in_app
from places import ATLANTA, PlacesError, fetch_place, recent_reviews
from standards import ADDRESS, LOCATION


def fictional_place():
    return dict(id="test", displayName={"text": LOCATION}, formattedAddress=ADDRESS,
                googleMapsUri="https://example.org", reviews=[dict(
                    rating=3, authorAttribution={"displayName": "Fictional author"},
                    originalText={"text": "Fictional test feedback"},
                    publishTime=datetime.now(ATLANTA).isoformat())])


class FeedbackTests(TestCase):
    def test_dates(self):
        data = {"reviews": [{"publishTime": stamp} for stamp in
                            ["2024-02-29T04:59:59Z", "2024-02-29T05:00:00Z", "2024-06-02T00:00:00Z"]]}
        self.assertEqual([d for d, _ in recent_reviews(data, date(2024, 5, 31))], [date(2024, 2, 29)])

    @patch("settings.dotenv_values", return_value={"GOOGLE_MAPS_API_KEY": "test"})
    @patch("places.requests.post")
    def test_location(self, post, config):
        post.return_value.status_code = 200
        place = fictional_place()
        post.return_value.json.return_value = {"places": [place]}
        self.assertEqual(fetch_place("")["id"], "test")
        place["formattedAddress"] = "Elsewhere"
        with self.assertRaises(PlacesError):
            fetch_place("")

    @patch("feedback_ui.fetch_place")
    @patch("gemini_client.requests.post")
    def test_isolation(self, gemini, fetch):
        self.enterContext(patch("report_store.reports", return_value=[]))
        self.enterContext(patch("report_store.trend_rows", return_value=[]))
        place = fictional_place()
        fetch.return_value = place
        app = signed_in_app(self)
        fetch.assert_not_called()
        def load():
            next(b for b in app.button if b.label == "Load Google Maps reviews").click().run()
            self.assertFalse(app.exception)
        load()
        self.assertIn("Fictional test feedback", app.text.values)
        self.assertTrue(any("Low rating" in x for x in app.markdown.values))
        place["reviews"][0]["rating"] = 4
        load()
        self.assertTrue(app.info)
        fetch.side_effect = PlacesError("Test unavailable")
        load()
        self.assertTrue(app.warning)
        self.assertFalse(app.button[0].disabled)
        gemini.assert_not_called()
