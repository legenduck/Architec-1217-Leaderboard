"""실습 2 강사용 리더보드 서버.

수강생의 실습 사이트가 이 서버에 접속해 리더보드를 받아 가고, 자기 실행 기록 하나를 올린다.
같은 네트워크의 다른 PC에서 접속할 수 있게 0.0.0.0에서 듣는다.

  start.bat                     (Windows. 필요한 것을 설치하고 이 파일을 실행한다)
  python server.py              (포트 8000)
  python server.py --port 9000

한 사람은 "이름 + 접속한 PC의 IP"로 구분한다. 같은 사람이 다시 올리면 더 좋은 기록만 남긴다.
기록은 leaderboard.json에 저장한다. 처음부터 다시 시작하려면 서버를 끄고 이 파일을 지운다.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from scoring import SCORING_TEXT, better, score

HERE = Path(__file__).resolve().parent
DATA_FILE = HERE / "leaderboard.json"
DEFAULT_PORT = 8000
MAX_NAME = 20


class Upload(BaseModel):
    name: str
    passed: int = Field(ge=0)
    total: int = Field(gt=0, le=100_000)
    cost_usd: float = Field(ge=0, le=10_000)
    elapsed_seconds: float = Field(ge=0, le=10_000_000)


def clean_name(name: str) -> str:
    """이름의 앞뒤 공백을 떼고, 사이의 공백·줄바꿈은 한 칸으로 줄인다."""
    return " ".join("".join(ch if ch.isprintable() else " " for ch in name).split())


class Board:
    """올라온 기록. 열쇠는 "이름|IP"이고, 바뀔 때마다 파일에 적는다."""

    def __init__(self, data_file: Path) -> None:
        self.data_file = data_file
        self.lock = threading.Lock()
        self.entries: dict[str, dict] = {}
        if data_file.is_file():
            self.entries = json.loads(data_file.read_text(encoding="utf-8")).get("entries", {})

    @staticmethod
    def key(name: str, ip: str) -> str:
        return f"{name}|{ip}"

    def _save(self) -> None:
        temporary = self.data_file.with_suffix(".tmp")
        temporary.write_text(json.dumps({"entries": self.entries}, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.data_file)

    def put(self, name: str, ip: str, upload: Upload) -> tuple[bool, dict]:
        """기록을 올린다. 같은 사람의 기록이 이미 있으면 더 좋은 쪽만 남긴다. (새 기록을 남겼는지, 남은 기록)"""
        entry = {
            "name": name,
            "ip": ip,
            "passed": upload.passed,
            "total": upload.total,
            "cost_usd": upload.cost_usd,
            "elapsed_seconds": upload.elapsed_seconds,
            "uploaded_at": time.time(),
        }
        with self.lock:
            key = self.key(name, ip)
            old = self.entries.get(key)
            if old is not None and better(old) <= better(entry):
                return False, old
            self.entries[key] = entry
            self._save()
            return True, entry

    def ranked(self) -> list[tuple[str, dict]]:
        with self.lock:
            return sorted(self.entries.items(), key=lambda item: better(item[1]))


def public(entry: dict, rank: int, mine: bool) -> dict:
    """화면에 내보내는 한 줄. IP는 내보내지 않는다."""
    return {
        "rank": rank,
        "name": entry["name"],
        "passed": entry["passed"],
        "total": entry["total"],
        "cost_usd": entry["cost_usd"],
        "elapsed_seconds": entry["elapsed_seconds"],
        "score": score(entry["passed"], entry["total"], entry["cost_usd"]),
        "mine": mine,
    }


MAX_ADDRESSES = 3


def local_addresses() -> list[str]:
    """이 PC의 IP. 수강생에게 알려 줄 주소다. 바깥으로 나갈 때 쓰는 주소를 맨 앞에 두고, 많으면 앞의 몇 개만 알린다."""
    found: list[str] = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("10.255.255.255", 1))  # 실제로 보내지는 않는다. 바깥으로 나갈 때 쓰는 주소만 알아낸다.
            found.append(probe.getsockname()[0])
    except OSError:
        pass
    try:
        found.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    except OSError:
        pass
    return [ip for ip in dict.fromkeys(found) if not ip.startswith("127.")][:MAX_ADDRESSES]


def create_app(data_file: Path = DATA_FILE, port: int = DEFAULT_PORT) -> FastAPI:
    app = FastAPI(title="실습 2 리더보드", docs_url=None, redoc_url=None, openapi_url=None)
    board = Board(data_file)

    def client_ip(request: Request) -> str:
        return request.client.host if request.client else "unknown"

    def listing(name: str, ip: str) -> list[dict]:
        mine = Board.key(name, ip)
        return [public(entry, rank, key == mine) for rank, (key, entry) in enumerate(board.ranked(), start=1)]

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse({"detail": "보낸 값이 올바르지 않습니다."}, status_code=400)

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(HERE / "board.html", headers={"Cache-Control": "no-store"})

    @app.get("/api/info")
    def info() -> dict:
        return {"addresses": local_addresses(), "port": port, "scoring": SCORING_TEXT}

    @app.get("/api/leaderboard")
    def leaderboard(request: Request, name: str = "") -> dict:
        return {"entries": listing(clean_name(name), client_ip(request)), "scoring": SCORING_TEXT}

    @app.post("/api/entries")
    def upload(request: Request, body: Upload) -> JSONResponse:
        name = clean_name(body.name)
        if not 1 <= len(name) <= MAX_NAME:
            return JSONResponse({"detail": f"이름은 1~{MAX_NAME}자로 적어 주세요."}, status_code=400)
        if body.passed > body.total:
            return JSONResponse({"detail": "보낸 값이 올바르지 않습니다."}, status_code=400)
        ip = client_ip(request)
        saved, _ = board.put(name, ip, body)
        entries = listing(name, ip)
        message = "기록을 올렸습니다." if saved else "이미 올린 기록이 더 좋아서 그대로 두었습니다."
        return JSONResponse({"saved": saved, "message": message, "entries": entries, "scoring": SCORING_TEXT})

    return app


def port_is_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        # 서버를 방금 껐다 켠 경우를 "쓰이는 중"으로 보지 않게 한다(서버 자신도 이렇게 연다).
        # Windows에서는 이 설정이 쓰이고 있는 포트에도 붙게 해 주므로 넣지 않는다.
        if os.name != "nt":
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            probe.bind(("0.0.0.0", port))
        except OSError:
            return False
    return True


def main() -> int:
    parser = argparse.ArgumentParser(description="실습 2 강사용 리더보드 서버")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="이 PC의 브라우저에 리더보드를 열지 않는다")
    args = parser.parse_args()
    if not port_is_free(args.port):
        print(f"포트 {args.port}은 이미 다른 프로그램이 쓰고 있습니다.")
        print(f"다른 포트로 실행하세요. 예: start.bat --port {args.port + 1}")
        return 2
    print("실습 2 리더보드 서버를 시작합니다.")
    print(f"  이 PC에서 보기:   http://127.0.0.1:{args.port}")
    for ip in local_addresses():
        print(f"  수강생 입력 값:   IP {ip}   포트 {args.port}")
    print("  끝내려면 Ctrl+C를 누릅니다.\n", flush=True)
    if not args.no_browser:
        threading.Timer(1.0, webbrowser.open, [f"http://127.0.0.1:{args.port}"]).start()
    uvicorn.run(create_app(DATA_FILE, args.port), host="0.0.0.0", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
