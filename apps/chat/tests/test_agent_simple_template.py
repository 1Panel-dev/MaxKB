from django.test import SimpleTestCase

from application.models import Application, ApplicationVersion
from chat.template.agent_simple import build_workflow


class AgentSimpleTemplateTests(SimpleTestCase):
    def test_unset_no_references_prompt_uses_the_current_question(self):
        for model_setting in ({}, {"no_references_prompt": None}):
            with self.subTest(model_setting=model_setting):
                application = ApplicationVersion(model_setting=model_setting, knowledge_ids=[])
                workflow = build_workflow(application)

                fallback_prompt = workflow["nodes"][10]["properties"]["node_data"]["prompt"]
                self.assertEqual(fallback_prompt, "{{开始.question}}")

    def test_explicit_no_references_prompt_still_supports_question_reference(self):
        application = ApplicationVersion(
            model_setting={"no_references_prompt": "Clarify: {question}"},
            knowledge_ids=[],
        )

        workflow = build_workflow(application)

        fallback_prompt = workflow["nodes"][10]["properties"]["node_data"]["prompt"]
        self.assertEqual(fallback_prompt, "Clarify: {{开始.question}}")

    def test_explicit_empty_no_references_prompt_is_preserved(self):
        application = ApplicationVersion(model_setting={"no_references_prompt": ""}, knowledge_ids=[])

        workflow = build_workflow(application)

        fallback_prompt = workflow["nodes"][10]["properties"]["node_data"]["prompt"]
        self.assertEqual(fallback_prompt, "")

    def test_debug_and_published_agents_keep_the_two_kinds_of_knowledge_apart(self):
        for model in (Application, ApplicationVersion):
            with self.subTest(model=model.__name__):
                workflow = build_workflow(model(knowledge_ids=["kb"], skill_knowledge_ids=["skill"]))
                data = [node["properties"].get("node_data") or {} for node in workflow["nodes"]]
                self.assertEqual(data[2]["knowledge_id_list"], ["kb"])
                self.assertEqual([data[i]["skill_knowledge_ids"] for i in (5, 10)], [["skill"], ["skill"]])
