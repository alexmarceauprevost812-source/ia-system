import unittest

from ios_ia.models import ActionRequest
from ios_ia.planners import (
    PlanningError,
    RuleBasedPlanner,
    extract_json_object,
    request_from_json,
)


class PlannerTests(unittest.TestCase):
    def test_extracts_json_without_markdown(self):
        value = extract_json_object(
            'Réponse :\n{"action":"respond","arguments":{"message":"Bonjour"}}'
        )
        self.assertEqual(value["action"], "respond")

    def test_rejects_invalid_json(self):
        with self.assertRaises(PlanningError):
            extract_json_object("aucun json ici")

    def test_builds_action_request(self):
        request = request_from_json(
            '{"action":"list_files","arguments":{"path":"."}}'
        )
        self.assertEqual(request.name, "list_files")
        self.assertEqual(request.arguments, {"path": "."})

    def test_rejects_non_object_arguments(self):
        with self.assertRaises(PlanningError):
            request_from_json('{"action":"respond","arguments":[]}')

    def test_rules_open_application(self):
        request = RuleBasedPlanner().plan("Ouvre l'application Firefox")
        self.assertEqual(
            request, ActionRequest("open_application", {"name": "firefox"})
        )

    def test_rules_list_files(self):
        request = RuleBasedPlanner().plan("Liste les fichiers")
        self.assertEqual(request, ActionRequest("list_files", {"path": "."}))

    def test_rules_unknown_request_does_not_invent_action(self):
        request = RuleBasedPlanner().plan("Raconte-moi une histoire")
        self.assertEqual(request.name, "respond")


if __name__ == "__main__":
    unittest.main()
