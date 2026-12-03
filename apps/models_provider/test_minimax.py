# coding=utf-8
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from langchain_core.messages import HumanMessage, ToolMessage, message_chunk_to_message


class MiniMaxProviderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from django.conf import settings

        if not settings.configured:
            settings.configure(USE_I18N=False)
        # Isolate application services; provider lookup, forms and SDK transport stay real.
        dependencies = {
            'common.utils.common': SimpleNamespace(
                encryption=Mock(), get_file_content=Mock(), _remove_empty_lines=Mock()
            ),
            'maxkb.conf': SimpleNamespace(PROJECT_DIR=str(Path(__file__).resolve().parents[2])),
        }
        services = patch.dict('sys.modules', dependencies)
        services.start()
        cls.addClassCleanup(services.stop)
        from models_provider.impl.minimax_model_provider.minimax_model_provider import MiniMaxModelProvider

        cls.provider = MiniMaxModelProvider()

    def capture(self, name, base=None, params=None, stream=False, content='Hello'):
        captured = []

        def respond(request):
            body = json.loads(request.content)
            captured.append((str(request.url), body))
            if body.get('stream'):
                chunk = {
                    'id': 'test', 'object': 'chat.completion.chunk', 'created': 0, 'model': name,
                    'choices': [{'index': 0, 'delta': {'content': 'OK'}, 'finish_reason': None}],
                }
                return httpx.Response(
                    200, headers={'content-type': 'text/event-stream'},
                    text=f'data: {json.dumps(chunk)}\n\ndata: [DONE]\n\n',
                )
            return httpx.Response(200, json={
                'id': 'test', 'object': 'chat.completion', 'created': 0, 'model': name,
                'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'OK'},
                             'finish_reason': 'stop'}],
                'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2},
            })

        credential = self.provider.get_model_credential('LLM', name)
        options = credential.get_model_params_setting_form(name).get_default_form_data()
        options.update(params or {})
        with httpx.Client(transport=httpx.MockTransport(respond)) as client:
            model = self.provider.get_model(
                'LLM', name, {'api_key': 'test-key', 'api_base': base},
                http_client=client, max_retries=0, **options,
            )
            messages = [HumanMessage(content=content)]
            result = ''.join(chunk.content for chunk in model.stream(messages)) if stream else model.invoke(messages).content
            self.assertEqual(result, 'OK')
        self.assertEqual(len(captured), 1)
        return captured[0]

    def test_current_catalog_and_default(self):
        self.assertEqual(
            [model['name'] for model in self.provider.get_model_list('LLM')],
            ['MiniMax-M3.1-Flash', 'MiniMax-M3', 'MiniMax-M4'],
        )
        manager = self.provider.get_model_info_manage()
        self.assertEqual(manager.default_model_dict['LLM'].name, 'MiniMax-M3.1-Flash')

    def test_default_and_regional_requests(self):
        for name in ('MiniMax-M3.1-Flash', 'MiniMax-M3'):
            for base in (None, 'https://api.minimaxi.com/v1', 'https://api.minimax.io/v1'):
                for stream in (False, True):
                    with self.subTest(name=name, base=base, stream=stream):
                        url, body = self.capture(name, base, stream=stream)
                        self.assertEqual(url, (base or 'https://api.minimaxi.com/v1') + '/chat/completions')
                        self.assertEqual(body['model'], name)
                        self.assertEqual(body['max_completion_tokens'], 8192)
                        self.assertEqual(body['temperature'], 1.0)
                        self.assertTrue(body['reasoning_split'])
                        # Omission uses adaptive thinking and the API's default effort.
                        for key in ('thinking', 'reasoning_effort', 'service_tier'):
                            self.assertNotIn(key, body)

    def test_m4_form_and_chat_requests(self):
        name = 'MiniMax-M4'
        form = self.provider.get_model_credential('LLM', name).get_model_params_setting_form(name)
        fields = {field['field']: field for field in form.to_form_list()}
        self.assertEqual(fields['max_tokens']['attrs']['max'], 262144)
        self.assertEqual(form.get_default_form_data(), {'max_tokens': 8192, 'reasoning_effort': 'max'})
        selector = fields['reasoning_effort']
        levels = ['low', 'medium', 'high', 'xhigh', 'max']
        self.assertEqual([o[selector['value_field']] for o in selector['option_list']], levels)
        content = [
            {'type': 'text', 'text': 'Describe the media.'},
            {'type': 'image_url', 'image_url': {'url': 'https://example.com/image.png'}},
            {'type': 'video_url', 'video_url': {'url': 'https://example.com/video.mp4'}},
        ]
        for level in levels:
            with self.subTest(level=level):
                url, body = self.capture(name, 'https://api.minimax.cn/v1',
                                         {'max_tokens': 262144, 'reasoning_effort': level}, content=content)
                self.assertEqual(url, 'https://api.minimax.cn/v1/chat/completions')
                self.assertEqual(body['max_completion_tokens'], 262144)
                self.assertEqual(body['reasoning_effort'], level)
                self.assertEqual(body['messages'][0]['content'], content)
        for base in (None, 'https://api.minimax.io/v1'):
            url, body = self.capture(name, base, stream=True)
            self.assertEqual(url, (base or 'https://api.minimaxi.com/v1') + '/chat/completions')
            self.assertEqual(body['model'], name)
            self.assertEqual(body['reasoning_effort'], 'max')
            self.assertTrue(body['reasoning_split'])
            self.assertNotIn('thinking', body)

    def test_m4_tool_followup_preserves_reasoning(self):
        tool = {'type': 'function', 'function': {'name': 'lookup', 'parameters': {'type': 'object'}}}
        call = {'id': 'lookup-1', 'type': 'function', 'function': {'name': 'lookup', 'arguments': '{}'}}
        reasoning = 'Look up the reference value.'
        for streaming in (False, True):
            with self.subTest(streaming=streaming):
                captured = []

                def respond(request):
                    captured.append(json.loads(request.content))
                    response = {'id': 'test', 'model': 'MiniMax-M4', 'created': 0, 'object': 'chat.completion'}
                    if len(captured) == 1:
                        message = {'role': 'assistant', 'content': None, 'reasoning_content': reasoning,
                                   'tool_calls': [call]}
                        if streaming:
                            delta = {**message, 'tool_calls': [{'index': 0, **call}]}
                            response.update(object='chat.completion.chunk', choices=[
                                {'index': 0, 'delta': delta, 'finish_reason': 'tool_calls'}])
                            return httpx.Response(200, headers={'content-type': 'text/event-stream'},
                                                  text=f'data: {json.dumps(response)}\n\ndata: [DONE]\n\n')
                        response['choices'] = [{'index': 0, 'message': message, 'finish_reason': 'tool_calls'}]
                    else:
                        response['choices'] = [{'index': 0, 'message': {'role': 'assistant', 'content': '43'},
                                                'finish_reason': 'stop'}]
                    return httpx.Response(200, json=response)

                with httpx.Client(transport=httpx.MockTransport(respond)) as client:
                    model = self.provider.get_model('LLM', 'MiniMax-M4', {'api_key': 'test-key'},
                                                    http_client=client, max_retries=0).bind_tools([tool])
                    messages = [HumanMessage(content='Look up the reference value.')]
                    if streaming:
                        chunks = iter(model.stream(messages))
                        combined = next(chunks)
                        for chunk in chunks:
                            combined += chunk
                        reply = message_chunk_to_message(combined)
                    else:
                        reply = model.invoke(messages)
                    self.assertEqual(reply.additional_kwargs['reasoning_content'], reasoning)
                    answer = model.invoke([*messages, reply, ToolMessage(content='43', tool_call_id='lookup-1')])
                    self.assertEqual(answer.content, '43')
                self.assertEqual(captured[0]['tools'], [tool])
                replay = captured[1]['messages'][1]
                self.assertEqual(replay['tool_calls'], [call])
                self.assertEqual(replay['reasoning_content'], reasoning)
                self.assertEqual(captured[1]['messages'][2]['tool_call_id'], 'lookup-1')

    def test_saved_and_custom_names_survive_default_adapter_lookup(self):
        for name in ('MiniMax-M2.7', 'MiniMax-M2.7-highspeed', 'MiniMax-M2.5',
                     'MiniMax-M2.5-highspeed', 'saved-custom-model'):
            with self.subTest(name=name):
                url, body = self.capture(name, 'https://proxy.example/v1', {'max_tokens': 321})
                self.assertEqual(url, 'https://proxy.example/v1/chat/completions')
                self.assertEqual(body['model'], name)
                self.assertEqual(body['max_completion_tokens'], 321)

    def test_flash_output_limit_is_model_specific(self):
        for name, maximum in (('MiniMax-M3.1-Flash', 524288), ('MiniMax-M3', 192000),
                              ('MiniMax-M2.7', 192000), ('saved-custom-model', 192000)):
            with self.subTest(name=name):
                form = self.provider.get_model_credential('LLM', name).get_model_params_setting_form(name)
                self.assertEqual(form.max_tokens.attrs['max'], maximum)
                self.assertEqual(form.get_default_form_data()['max_tokens'], 8192)
                self.assertEqual(next(field for field in form.to_form_list() if field['field'] == 'max_tokens')
                                 ['attrs']['max'], maximum)
        _, body = self.capture('MiniMax-M3.1-Flash', params={'max_tokens': 524288})
        self.assertEqual(body['max_completion_tokens'], 524288)

    def test_explicit_thinking_effort_and_multimodal_content(self):
        content = [
            {'type': 'text', 'text': 'Describe this image'},
            {'type': 'image_url', 'image_url': {'url': 'https://example.com/image.png'}},
        ]
        for effort in ('low', 'medium', 'high', 'xhigh', 'max'):
            with self.subTest(effort=effort):
                _, body = self.capture('MiniMax-M3.1-Flash', params={
                    'reasoning_effort': effort, 'extra_body': {'thinking': {'type': 'adaptive'}},
                }, content=content)
                self.assertEqual(body['reasoning_effort'], effort)
                self.assertEqual(body['thinking'], {'type': 'adaptive'})
                self.assertEqual(body['messages'][0]['content'], content)
                self.assertTrue(body['reasoning_split'])
                self.assertNotIn('service_tier', body)
        _, body = self.capture('MiniMax-M3', params={'extra_body': {'thinking': {'type': 'disabled'}}})
        self.assertEqual(body['thinking'], {'type': 'disabled'})

    def test_nontext_catalogs_are_preserved(self):
        expected = {
            'TTS': ['speech-2.8-hd', 'speech-2.8-turbo'],
            'TTI': ['image-01'],
            'TTV': ['MiniMax-H3', 'MiniMax-H3-Max', 'MiniMax-Hailuo-2.3'],
            'ITV': ['MiniMax-H3', 'MiniMax-H3-Max', 'MiniMax-Hailuo-2.3'],
        }
        for model_type, names in expected.items():
            with self.subTest(model_type=model_type):
                self.assertEqual([model['name'] for model in self.provider.get_model_list(model_type)], names)
                self.assertEqual(self.provider.get_model_info_manage().default_model_dict[model_type].name, names[0])


if __name__ == '__main__':
    unittest.main()
