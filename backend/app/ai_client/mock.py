from typing import List, Dict, Any, Optional, Iterator


class MockAzureOpenAIClient:
    def __init__(self, *args, **kwargs):
        pass

    def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 2000,
        **kwargs
    ) -> Dict[str, Any]:
        last_message = ""
        if messages:
            last_msg = messages[-1]
            if isinstance(last_msg, dict) and "content" in last_msg:
                last_message = str(last_msg["content"])

        return {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": f"Mock response to: {last_message[:50]}..."
                    },
                    "finish_reason": "stop"
                }
            ],
            "usage": {
                "prompt_tokens": 10,
                "completion_tokens": 20,
                "total_tokens": 30
            },
            "model": "mock-gpt-4"
        }

    def embeddings(self, text: str, engine: Optional[str] = None) -> List[float]:
        """Deterministic hashed bag-of-words vector.

        Texts sharing vocabulary get a high cosine similarity and unrelated texts a
        low one, so retrieval behaves sensibly in mock mode (a constant vector made
        every chunk look identical).
        """
        import hashlib
        import math
        import re

        dim = 512
        vec = [0.0] * dim
        stop = {"the", "a", "an", "is", "are", "of", "to", "in", "for", "on", "and", "or", "my", "i", "do", "we",
                "what", "how", "our", "your", "can", "it", "this", "that", "with", "be", "me", "you"}
        for tok in re.findall(r"[a-z0-9]+", (text or "").lower()):
            if tok in stop or len(tok) < 2:
                continue
            idx = int(hashlib.md5(tok.encode()).hexdigest(), 16) % dim
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0:
            vec[0] = 1.0
            return vec
        return [v / norm for v in vec]

    def chat_completion_stream(
        self,
        messages: List[Dict[str, Any]],
        temperature: float = 0.7,
        max_tokens: int = 2000,
        **kwargs
    ) -> Iterator[str]:
        response = self.chat_completion(
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs
        )
        text = (
            response.get("choices", [{}])[0]
            .get("message", {})
            .get("content", "")
        )
        for token in str(text).split(" "):
            if token:
                yield token + " "
