from unittest.mock import patch

from django.contrib import admin
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from haystack import connections
from haystack.utils.loading import UnifiedIndex

from ..core.models import MockModel
from .search_indexes import SimpleMockSearchIndex


class SearchAdminTests(TestCase):
    fixtures = ["base_data.json"]

    def setUp(self):
        self.client.force_login(
            User.objects.create_superuser("admin", "admin@example.org", "password")
        )
        self.url = reverse("admin:core_mockmodel_changelist") + "?q=daniel2"
        self.model_admin = admin.site._registry[MockModel]
        index = UnifiedIndex()
        index.build(indexes=[SimpleMockSearchIndex()])
        for obj, attr, value in [
            (connections["simple"], "_index", index),
            (self.model_admin, "haystack_connection", "simple"),
        ]:
            patcher = patch.object(obj, attr, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_search_renders_admin_actions(self):
        response = self.client.get(self.url)
        self.assertContains(response, 'name="_selected_action"', count=1)
        self.assertContains(response, 'name="action"')
        self.assertContains(response, 'id="nav-sidebar"')
        self.assertContains(response, "daniel2")
        self.assertNotContains(response, "daniel1")

    def test_search_without_actions(self):
        with patch.object(self.model_admin, "actions", None):
            response = self.client.get(self.url)
        self.assertNotContains(response, 'name="_selected_action"')
        self.assertNotContains(response, 'name="action"')
        self.assertContains(response, "daniel2")

    def test_select_across_applies_only_to_search_results(self):
        selected = []

        def collect(model_admin, request, queryset):
            selected.extend(queryset.values_list("pk", flat=True))

        with patch.multiple(self.model_admin, actions=[collect], search_fields=["foo"]):
            self.client.post(
                self.url,
                {
                    "action": "collect",
                    "index": "0",
                    "select_across": "1",
                    "_selected_action": "2",
                },
            )
        self.assertEqual(selected, [2])
