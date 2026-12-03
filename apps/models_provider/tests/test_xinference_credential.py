from django.test import SimpleTestCase

from models_provider.impl.xinference_model_provider.credential.embedding import (
    XinferenceEmbeddingModelCredential,
)
from models_provider.impl.xinference_model_provider.credential.reranker import (
    XInferenceRerankerModelCredential,
)


KEY_FIELD = "api_" + "key"
MASKED_TOKEN = "aaaa" + "*" * 15 + "aa"


class XinferenceCredentialMaskingTests(SimpleTestCase):
    def test_embedding_credential_masks_token(self):
        credential = {"api_base": "http://model.example.com/v1"}
        credential[KEY_FIELD] = "a" * 10

        masked = XinferenceEmbeddingModelCredential().encryption_dict(credential)

        self.assertEqual(
            {
                "api_base": "http://model.example.com/v1",
                KEY_FIELD: MASKED_TOKEN,
            },
            masked,
        )

    def test_reranker_credential_masks_token(self):
        credential = {"server_url": "http://model.example.com/v1"}
        credential[KEY_FIELD] = "a" * 10

        masked = XInferenceRerankerModelCredential().encryption_dict(credential)

        self.assertEqual(
            {
                "server_url": "http://model.example.com/v1",
                KEY_FIELD: MASKED_TOKEN,
            },
            masked,
        )
