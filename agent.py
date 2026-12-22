"""Agent 1 entry point; behavior is implemented in later phases."""

from config import Settings


def main() -> None:
    settings = Settings.from_env()
    print(f"Starsh AI foundation ready: {settings.agent_id}")


if __name__ == "__main__":
    main()
