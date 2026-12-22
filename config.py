"""Configuration shared by the standalone Agent 1 components."""

from dataclasses import dataclass
import os


@dataclass(frozen=True)
class Settings:
    agent_id: str = "agent_1"
    ollama_host: str = "http://127.0.0.1:11434"
    chat_model: str = "qwen2.5:1.5b"
    embedding_model: str = "all-minilm"
    database_url: str = "postgresql://starsh:starsh@127.0.0.1:5432/starsh_ai"
    inference_timeout_s: float = 180.0

    @classmethod
    def from_env(cls) -> "Settings":
        agent_id = os.getenv("STARSH_AGENT_ID", "agent_1")
        if agent_id != "agent_1":
            raise ValueError("STARSH_AGENT_ID must be agent_1")
        return cls(
            agent_id=agent_id,
            ollama_host=os.getenv("OLLAMA_HOST", cls.ollama_host),
            chat_model=os.getenv("STARSH_CHAT_MODEL", cls.chat_model),
            embedding_model=os.getenv("STARSH_EMBEDDING_MODEL", cls.embedding_model),
            database_url=os.getenv("DATABASE_URL", cls.database_url),
            inference_timeout_s=float(os.getenv("STARSH_INFERENCE_TIMEOUT_S", "180")),
        )
