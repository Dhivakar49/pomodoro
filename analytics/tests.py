from django.test import TestCase
from pomodoro.models import PomodoroSession
from tasks.models import Subject, Task


class AnalyticsAppTestCase(TestCase):
    """Integration tests for FocusAI Analytics page and API endpoint."""

    def test_analytics_page_renders(self):
        """GET /analytics/ renders the Analytics page."""
        response = self.client.get("/analytics/")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Total Sessions", response.content.decode("utf-8"))

    def test_get_analytics_aggregates_sessions_and_tasks(self):
        """GET /api/analytics/ returns accurate session, minute, and completed task counts."""
        subject = Subject.objects.create(name="Algorithms")
        PomodoroSession.objects.create(subject=subject, duration=25, completed=True)
        PomodoroSession.objects.create(subject=subject, duration=25, completed=True)
        PomodoroSession.objects.create(subject=subject, duration=25, completed=False)

        Task.objects.create(subject=subject, title="Task 1", completed=True)
        Task.objects.create(subject=subject, title="Task 2", completed=False)

        response = self.client.get("/api/analytics/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total_sessions"], 2)
        self.assertEqual(data["total_minutes"], 50)
        self.assertEqual(data["tasks_completed"], 1)
