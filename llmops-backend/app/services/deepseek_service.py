# 调用 DeepSeek 官方 API（兼容 OpenAI SDK，线程安全复用 HTTP Keep-Alive 连接池）。
import threading
from openai import OpenAI
from app.core.config import settings

_CLIENT_LOCK = threading.Lock()
_SHARED_CLIENTS: dict[tuple[str, str], OpenAI] = {}


def _get_deepseek_client() -> OpenAI:
    key = (settings.DEEPSEEK_API_KEY, settings.DEEPSEEK_BASE_URL)
    client = _SHARED_CLIENTS.get(key)
    if client is not None:
        return client
    with _CLIENT_LOCK:
        client = _SHARED_CLIENTS.get(key)
        if client is None:
            client = OpenAI(api_key=key[0], base_url=key[1], max_retries=2)
            _SHARED_CLIENTS[key] = client
        return client


class DeepSeekService:
    def chat(self, query: str, system_prompt: str, model_name: str | None = None,
             temperature: float = 0.7, top_p: float = 0.9,
             history: list[dict] | None = None) -> dict:
        if not settings.DEEPSEEK_API_KEY or settings.DEEPSEEK_API_KEY == "your_deepseek_api_key":
            raise ValueError("DEEPSEEK_API_KEY 未配置，请在 backend/.env 中填写真实 DeepSeek Key。")
        model = model_name or settings.DEEPSEEK_MODEL
        client = _get_deepseek_client()

        # 会话记忆：system -> 历史(用户/助手) -> 当前问题
        messages = [{"role": "system", "content": system_prompt}]
        for msg in history or []:
            messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": query})

        response = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            top_p=top_p,
            timeout=100,
        )
        message = response.choices[0].message
        answer = message.content or ""
        # deepseek-reasoner 会把思考过程放在 reasoning_content 字段里，deepseek-chat 没有
        reasoning = getattr(message, "reasoning_content", "") or ""
        return {
            "answer": answer,
            "reasoning": reasoning,
            "model_provider": "deepseek",
            "model_name": model,
            "total_tokens": response.usage.total_tokens if response.usage else 0,
        }

    def chat_stream(
        self,
        query: str,
        system_prompt: str,
        model_name: str | None = None,
        temperature: float = 0.7,
        top_p: float = 0.9,
        history: list[dict] | None = None,
    ):
        """流式生成：先产出 reasoning 分片，再产出 content 分片，最后产出 done 汇总。

        产出格式：{"reasoning": str} / {"content": str} / {"done": True, ...汇总...}
        """
        if not settings.DEEPSEEK_API_KEY or settings.DEEPSEEK_API_KEY == "your_deepseek_api_key":
            raise ValueError("DEEPSEEK_API_KEY 未配置，请在 backend/.env 中填写真实 DeepSeek Key。")
        model = model_name or settings.DEEPSEEK_MODEL
        client = _get_deepseek_client()

        messages = [{"role": "system", "content": system_prompt}]
        for msg in history or []:
            messages.append({"role": msg["role"], "content": msg["content"]})
        messages.append({"role": "user", "content": query})

        stream = client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            top_p=top_p,
            timeout=100,
            stream=True,
            # 让服务端在最后一个分片带上 usage（deepseek 官方支持）
            stream_options={"include_usage": True},
        )

        answer_parts: list[str] = []
        reasoning_parts: list[str] = []
        total_tokens = 0
        for chunk in stream:
            usage = getattr(chunk, "usage", None)
            if usage is not None:
                total_tokens = usage.total_tokens or total_tokens
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            delta = choices[0].delta
            # deepseek-reasoner 的思考过程在 reasoning_content 里；deepseek-chat 没有
            reasoning = getattr(delta, "reasoning_content", None)
            if reasoning:
                reasoning_parts.append(reasoning)
                yield {"reasoning": reasoning}
            content = getattr(delta, "content", None)
            if content:
                answer_parts.append(content)
                yield {"content": content}

        yield {
            "done": True,
            "answer": "".join(answer_parts),
            "reasoning": "".join(reasoning_parts),
            "model_provider": "deepseek",
            "model_name": model,
            "total_tokens": total_tokens,
        }

    def chat_with_tools(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model_name: str | None = None,
        temperature: float = 0.2,
        top_p: float = 0.9,
    ) -> dict:
        """支持 OpenAI Function Calling 的同步对话，返回归一化后的 content 与 tool_calls。"""
        if not settings.DEEPSEEK_API_KEY or settings.DEEPSEEK_API_KEY == "your_deepseek_api_key":
            raise ValueError("DEEPSEEK_API_KEY 未配置，请在 backend/.env 中填写真实 DeepSeek Key。")
        model = model_name or settings.DEEPSEEK_MODEL
        client = _get_deepseek_client()

        kwargs: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "top_p": top_p,
            "timeout": 100,
        }
        if tools:
            kwargs["tools"] = tools

        response = client.chat.completions.create(**kwargs)
        choice = response.choices[0]
        message = choice.message
        raw_calls = getattr(message, "tool_calls", None) or []
        tool_calls = []
        for idx, tc in enumerate(raw_calls):
            fn = getattr(tc, "function", None)
            tool_calls.append({
                "id": getattr(tc, "id", None) or f"call_{idx}",
                "name": getattr(fn, "name", "") if fn else "",
                "arguments": (getattr(fn, "arguments", "") if fn else "") or "{}",
            })
        return {
            "content": message.content or "",
            "reasoning": getattr(message, "reasoning_content", "") or "",
            "tool_calls": tool_calls,
            "finish_reason": getattr(choice, "finish_reason", None) or ("tool_calls" if tool_calls else "stop"),
            "model_provider": "deepseek",
            "model_name": model,
            "total_tokens": response.usage.total_tokens if response.usage else 0,
        }

    def chat_with_tools_stream(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model_name: str | None = None,
        temperature: float = 0.2,
        top_p: float = 0.9,
    ):
        """支持流式 tool_calls 增量拼接的对话，产出 reasoning / content 分片及最终 done 汇总。"""
        if not settings.DEEPSEEK_API_KEY or settings.DEEPSEEK_API_KEY == "your_deepseek_api_key":
            raise ValueError("DEEPSEEK_API_KEY 未配置，请在 backend/.env 中填写真实 DeepSeek Key。")
        model = model_name or settings.DEEPSEEK_MODEL
        client = _get_deepseek_client()

        kwargs: dict = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
            "top_p": top_p,
            "timeout": 100,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if tools:
            kwargs["tools"] = tools

        stream = client.chat.completions.create(**kwargs)
        content_parts: list[str] = []
        reasoning_parts: list[str] = []
        tool_call_map: dict[int, dict] = {}
        finish_reason = "stop"
        total_tokens = 0

        for chunk in stream:
            usage = getattr(chunk, "usage", None)
            if usage is not None:
                total_tokens = usage.total_tokens or total_tokens
            choices = getattr(chunk, "choices", None) or []
            if not choices:
                continue
            choice = choices[0]
            if getattr(choice, "finish_reason", None):
                finish_reason = choice.finish_reason
            delta = choice.delta
            reasoning = getattr(delta, "reasoning_content", None)
            if reasoning:
                reasoning_parts.append(reasoning)
                yield {"reasoning": reasoning}
            content = getattr(delta, "content", None)
            if content:
                content_parts.append(content)
                yield {"content": content}
            delta_calls = getattr(delta, "tool_calls", None) or []
            for tc in delta_calls:
                idx = getattr(tc, "index", 0) or 0
                slot = tool_call_map.setdefault(
                    idx, {"id": f"call_{idx}", "name": "", "arguments": ""}
                )
                tc_id = getattr(tc, "id", None)
                if tc_id:
                    slot["id"] = tc_id
                fn = getattr(tc, "function", None)
                if fn is not None:
                    fn_name = getattr(fn, "name", None)
                    if fn_name:
                        slot["name"] += fn_name
                    fn_args = getattr(fn, "arguments", None)
                    if fn_args:
                        slot["arguments"] += fn_args

        tool_calls = [tool_call_map[k] for k in sorted(tool_call_map)]
        yield {
            "done": True,
            "content": "".join(content_parts),
            "reasoning": "".join(reasoning_parts),
            "tool_calls": tool_calls,
            "finish_reason": finish_reason,
            "model_provider": "deepseek",
            "model_name": model,
            "total_tokens": total_tokens,
        }
