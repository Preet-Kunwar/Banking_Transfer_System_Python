"""Launch all 5 FastAPI banking microservices locally with unified log streaming."""

import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

SERVICES = [
    ("account-service", 8081),
    ("transaction-service", 8082),
    ("fraud-detection-service", 8084),
    ("notification-service", 8085),
    ("api-gateway", 8080),
]


def stream_output(name: str, pipe) -> None:
    try:
        for line in iter(pipe.readline, ""):
            if line:
                print(f"[{name}] {line}", end="", flush=True)
    finally:
        pipe.close()


def main() -> int:
    python_exe = sys.executable
    processes: list[tuple[str, subprocess.Popen]] = []

    print("Starting all 5 FastAPI banking services on localhost...")
    try:
        for name, port in SERVICES:
            service_dir = ROOT / name
            proc = subprocess.Popen(
                [python_exe, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", str(port)],
                cwd=str(service_dir),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            processes.append((name, proc))
            t = threading.Thread(target=stream_output, args=(name, proc.stdout), daemon=True)
            t.start()
            print(f"Launched {name} on http://localhost:{port} (pid={proc.pid})")
            time.sleep(0.6)

        print("\nAll FastAPI services are running. Press Ctrl+C to stop all services.\n")
        while True:
            for name, proc in processes:
                code = proc.poll()
                if code is not None:
                    print(f"[{name}] exited unexpectedly with code {code}")
                    return code
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nShutting down FastAPI services...")
        return 0
    finally:
        for name, proc in processes:
            if proc.poll() is None:
                proc.terminate()
        for name, proc in processes:
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.default_int_handler)
    raise SystemExit(main())
