"""Agent 1 entry point and injectable world integration."""

try:
    from .config import Settings
    from .memory.repository import Repository
    from .memory.embeddings import Embedder
    from .inference import DecisionModel
    from .simulation.runner import Runner
except ImportError:  # direct script execution
    from config import Settings
    from memory.repository import Repository
    from memory.embeddings import Embedder
    from inference import DecisionModel
    from simulation.runner import Runner

def create_agent(world, settings=None):
    settings = settings or Settings.from_env()
    return Runner(world, Repository(settings.database_url),
                  Embedder(settings.ollama_host, settings.embedding_model),
                  DecisionModel(settings.ollama_host, settings.chat_model, settings.inference_timeout_s))


def main() -> None:
    settings = Settings.from_env()
    print(f"Starsh AI Agent 1 ready: {settings.agent_id}. Inject a world into create_agent(world).")


if __name__ == "__main__":
    main()
