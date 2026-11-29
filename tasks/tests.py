import json
from django.test import TestCase
from .models import Subject, Task


class TasksAppTestCase(TestCase):
    """Integration tests for FocusAI Task management views and API endpoints."""

    def test_tasks_page_renders(self):
        """GET /tasks/ renders the Tasks management page with accessible form labels and filter controls."""
        response = self.client.get("/tasks/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode("utf-8")
        self.assertIn("Add a new task", html)
        self.assertIn('for="taskName"', html)
        self.assertIn('for="taskPomodoros"', html)
        self.assertIn('for="taskPriority"', html)
        self.assertIn('for="taskDueDate"', html)
        self.assertIn('id="taskFilterRow"', html)
        self.assertIn('data-filter="all"', html)
        self.assertIn('data-filter="high"', html)
        self.assertIn('data-filter="today"', html)
        self.assertIn('data-filter="completed"', html)

    def test_create_list_update_and_delete_task(self):
        """GET, POST, PATCH, and DELETE /api/tasks/ manage tasks and Pomodoro counts."""
        create_resp = self.client.post(
            "/api/tasks/",
            data=json.dumps({
                "title": "Review Machine Learning Lecture",
                "required_pomodoros": 3,
                "priority": "high",
            }),
            content_type="application/json",
        )
        self.assertEqual(create_resp.status_code, 200)
        task_id = create_resp.json()["id"]

        list_resp = self.client.get("/api/tasks/")
        self.assertEqual(list_resp.status_code, 200)
        tasks_list = list_resp.json()
        self.assertEqual(len(tasks_list), 1)
        self.assertEqual(tasks_list[0]["title"], "Review Machine Learning Lecture")

        patch_resp = self.client.patch(
            f"/api/tasks/{task_id}/",
            data=json.dumps({"completed_pomodoros": 1, "completed": True}),
            content_type="application/json",
        )
        self.assertEqual(patch_resp.status_code, 200)
        updated_task = Task.objects.get(id=task_id)
        self.assertEqual(updated_task.completed_pomodoros, 1)
        self.assertTrue(updated_task.completed)

        del_resp = self.client.delete(f"/api/tasks/{task_id}/")
        self.assertEqual(del_resp.status_code, 200)
        self.assertFalse(Task.objects.filter(id=task_id).exists())
