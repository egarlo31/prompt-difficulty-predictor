"""Minimal Ollama transport with no experiment statistics or persistence."""

from ollama import Client


class OllamaGateway:
    def __init__(self, host="http://localhost:11434", *, timeout=160, client=None):
        self.host = host
        self.timeout = timeout
        self.client = (
            client if client is not None else Client(host=host, timeout=timeout)
        )

    def is_connected(self, check_timeout=3.0) -> bool:
        """Check whether the Ollama server is reachable and active."""
        try:
            check_client = (
                self.client
                if hasattr(self.client, "_mock")
                else Client(host=self.host, timeout=check_timeout)
            )
            check_client.list()
            return True
        except Exception:
            return False

    def get_models(self, check_timeout=3.0):
        """Retrieve the list of installed model names from Ollama."""
        try:
            check_client = (
                self.client
                if hasattr(self.client, "_mock")
                else Client(host=self.host, timeout=check_timeout)
            )
            res = check_client.list()
            if hasattr(res, "models"):
                return [
                    getattr(m, "model", None) or getattr(m, "name", None)
                    for m in res.models
                ]
            elif isinstance(res, dict) and "models" in res:
                return [m.get("model") or m.get("name") for m in res["models"]]
            return []
        except Exception:
            return []

    def generate(
        self, prompt, *, model, options=None, keep_alive="10m", system=None, think=None
    ):
        request = {}
        if system is not None:
            request["system"] = system
        if think is not None:
            request["think"] = think
        return self.client.generate(
            model=model,
            prompt=prompt,
            stream=False,
            options=dict(options or {}),
            keep_alive=keep_alive,
            **request,
        )
