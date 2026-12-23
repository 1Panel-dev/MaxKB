from django.test import SimpleTestCase

from application.models import ApplicationVersion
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
