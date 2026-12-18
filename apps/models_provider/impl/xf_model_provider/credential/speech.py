from common.forms import BaseForm
from models_provider.base_model_provider import BaseModelCredential


class XunFeiSpeechCredential(BaseForm, BaseModelCredential):
    def encryption_dict(self, model: dict):
        masked = dict(model)
        for field in ("spark_api_key", "spark_api_secret"):
            if model.get(field):
                masked[field] = self.encryption(model[field])
        return masked
