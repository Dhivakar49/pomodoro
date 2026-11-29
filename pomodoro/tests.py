import json
from django.test import TestCase
from tasks.models import Subject
from .models import PomodoroSession


class PomodoroAppTestCase(TestCase):
    """Integration tests for FocusAI Pomodoro timer views and API endpoints."""

    def setUp(self):
        self.subject = Subject.objects.create(name="Computer Science")

    def test_dashboard_page_renders(self):
        """GET / renders the Focus Timer dashboard page."""
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("FocusAI", response.content.decode("utf-8"))

    def test_start_and_complete_pomodoro_session(self):
        """POST /api/pomodoro/start/ and POST /api/pomodoro/complete/ manage session lifecycle."""
        start_resp = self.client.post(
            "/api/pomodoro/start/",
            data=json.dumps({"subject_id": self.subject.id}),
            content_type="application/json",
        )
        self.assertEqual(start_resp.status_code, 200)
        session_id = start_resp.json()["id"]

        complete_resp = self.client.post(
            "/api/pomodoro/complete/",
            data=json.dumps({"session_id": session_id}),
            content_type="application/json",
        )
        self.assertEqual(complete_resp.status_code, 200)
        session = PomodoroSession.objects.get(id=session_id)
        self.assertTrue(session.completed)
        self.assertIsNotNone(session.end_time)

    def test_save_pomodoro_and_get_stats(self):
        """POST /api/pomodoro/save/ saves a completed session and GET /api/pomodoro/stats/ aggregates minutes."""
        save_resp = self.client.post(
            "/api/pomodoro/save/",
            data=json.dumps({"subject_id": self.subject.id, "duration": 25}),
            content_type="application/json",
        )
        self.assertEqual(save_resp.status_code, 200)
        self.assertIn("session_id", save_resp.json())

        stats_resp = self.client.get("/api/pomodoro/stats/")
        self.assertEqual(stats_resp.status_code, 200)
        stats_data = stats_resp.json()
        self.assertEqual(stats_data["total_minutes"], 25)
