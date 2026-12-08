# 统一封装模型调用，根据 provider 选择 Ollama 或 DeepSeek 。
from app.services.ollama_service import OllamaService
from app.services.deepseek_service import DeepSeekService
from app.core.config import settings

class LLMService:
    def __init__(self):
        self.ollama = OllamaService()
        self.deepseek = DeepSeekService()

    def chat(self, query: str, system_prompt: str, provider: str | None = None,
             model_name: str | None = None, temperature: float = 0.7, top_p: float = 0.9,
             history: list[dict] | None = None) -> dict:
        provider = provider or settings.DEFAULT_MODEL_PROVIDER
        if provider == "ollama":
            return self.ollama.chat(query, system_prompt, model_name, temperature, top_p, history)
        if provider == "deepseek":
            return self.deepseek.chat(query, system_prompt, model_name, temperature, top_p, history)
        raise ValueError(f"不支持的模型提供商：{provider}")

    def chat_stream(
        self,
        query: str,
        system_prompt: str,
        provider: str | None = None,
        model_name: str | None = None,
        temperature: float = 0.7,
        top_p: float = 0.9,
        history: list[dict] | None = None,
    ):
        provider = provider or settings.DEFAULT_MODEL_PROVIDER
        if provider == "ollama":
            yield from self.ollama.chat_stream(
                query, system_prompt, model_name, temperature, top_p, history
            )
            return
        if provider == "deepseek":
            yield from self.deepseek.chat_stream(
                query, system_prompt, model_name, temperature, top_p, history
            )
            return
        raise ValueError(f"不支持的模型提供商：{provider}")

    def chat_with_tools(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        provider: str | None = None,
        model_name: str | None = None,
        temperature: float = 0.2,
        top_p: float = 0.9,
    ) -> dict:
        provider = provider or settings.DEFAULT_MODEL_PROVIDER
        if provider == "ollama":
            return self.ollama.chat_with_tools(messages, tools, model_name, temperature, top_p)
        if provider == "deepseek":
            return self.deepseek.chat_with_tools(messages, tools, model_name, temperature, top_p)
        raise ValueError(f"不支持的模型提供商：{provider}")

    def chat_with_tools_stream(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        provider: str | None = None,
        model_name: str | None = None,
        temperature: float = 0.2,
        top_p: float = 0.9,
    ):
        provider = provider or settings.DEFAULT_MODEL_PROVIDER
        if provider == "ollama":
            yield from self.ollama.chat_with_tools_stream(
                messages, tools, model_name, temperature, top_p
            )
            return
        if provider == "deepseek":
            yield from self.deepseek.chat_with_tools_stream(
                messages, tools, model_name, temperature, top_p
            )
            return
        raise ValueError(f"不支持的模型提供商：{provider}")
