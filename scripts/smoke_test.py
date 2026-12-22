"""Run actual local Qwen inference and print a verification record."""
import json
import subprocess
import sys
import time
from pathlib import Path
import ollama
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from config import Settings

def main() -> None:
    settings = Settings.from_env()
    client = ollama.Client(host=settings.ollama_host, timeout=settings.inference_timeout_s)
    print('models:', [model.model for model in client.list().models])
    start = time.monotonic()
    response = client.generate(model=settings.chat_model, prompt='Reply with exactly: Starsh ready.', options={'temperature': 0})
    print(json.dumps({'model': response.model, 'response': response.response.strip(), 'latency_s': round(time.monotonic() - start, 3)}))
    subprocess.run(['free', '-h'], check=False)
    subprocess.run(['nvidia-smi', '--query-compute-apps=pid,used_gpu_memory', '--format=csv,noheader'], check=False)

if __name__ == '__main__':
    main()
