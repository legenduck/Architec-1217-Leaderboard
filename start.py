"""리더보드 시작 프로그램. start.bat이 찾은 Python으로 이 파일을 실행한다(직접 실행해도 된다).

하는 일 (순서대로):
  1. Python 버전을 다시 확인한다. 누가 이 파일을 직접 실행한 경우를 대비한다.
  2. 이 폴더 안에 가상환경(.venv)을 만들고 requirements.txt(FastAPI, uvicorn)를 설치한다. 이미 있으면 건너뛴다.
     처음 한 번은 인터넷 연결이 필요하다.
  3. 가상환경의 Python으로 server.py를 실행한다. 받은 인자(--port 등)는 그대로 넘긴다.
  4. 창에서 Ctrl+C를 누르면 서버를 닫는다.

종료 코드: 0 정상 종료 / 2 이유와 할 일을 안내하고 멈춤(start.bat은 창만 멈춰 둔다) / 그 밖의 코드는 예상하지 못한 오류다.

짜임은 실습 2의 start.py에서 가져왔다(가상환경 준비 부분). 1번이 오래된 Python에서도 안내를 띄울 수 있도록,
이 파일은 Python 3.8에서도 읽히는 문법만 쓴다.
"""

import os
import subprocess
import sys
import venv
from pathlib import Path
from typing import List

ROOT = Path(__file__).resolve().parent
MIN_PYTHON = (3, 10)
VENV = ROOT / ".venv"
REQUIREMENTS = ROOT / "requirements.txt"
# 설치를 마친 requirements.txt의 내용. 목록이 바뀌면 다시 설치한다.
INSTALLED = VENV / "leaderboard-requirements.txt"
STEPS = 2
INDENT = " " * 8


class Stop(Exception):
    """이유와 할 일을 안내하고 멈춘다. 인자는 화면에 보일 줄의 목록이다."""

    def __init__(self, lines: List[str]) -> None:
        super().__init__("\n".join(lines))
        self.lines = lines


def say(text: str = "") -> None:
    print(text, flush=True)


def step(number: int, text: str) -> None:
    say(f"  [{number}/{STEPS}] {text}")


def result(text: str) -> None:
    say(INDENT + text)


def _runs(*command: object) -> bool:
    """명령이 오류 없이 끝나는지만 본다."""
    try:
        done = subprocess.run(
            [str(part) for part in command],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def venv_python() -> Path:
    return VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def environment_ready(python: Path) -> bool:
    if not python.exists() or not INSTALLED.exists():
        return False
    if INSTALLED.read_text(encoding="utf-8") != REQUIREMENTS.read_text(encoding="utf-8"):
        return False
    return _runs(python, "-c", "import fastapi, uvicorn")


def prepare_environment() -> Path:
    """가상환경을 만들고 requirements.txt를 설치한다. 이미 되어 있으면 건너뛴다."""
    python = venv_python()
    if environment_ready(python):
        step(1, "리더보드용 Python 환경을 확인하는 중...")
        result("준비되어 있습니다.")
        return python

    step(1, "리더보드용 Python 환경을 준비하는 중...")
    if not _runs(python, "-m", "pip", "--version"):
        result("가상환경(.venv)을 만드는 중...")
        try:
            venv.EnvBuilder(with_pip=True, clear=True).create(VENV)
        except (OSError, subprocess.SubprocessError) as error:
            raise Stop([
                "이 폴더 안에 가상환경(.venv)을 만들지 못했습니다.",
                f"  {error}",
                "이 폴더에 쓸 수 있는지 확인한 뒤 다시 실행하세요.",
            ]) from None
    result("서버에 필요한 것(FastAPI, uvicorn)을 설치하는 중... (인터넷 연결이 필요합니다)")
    try:
        code = subprocess.run(
            [str(python), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(REQUIREMENTS)],
            cwd=ROOT,
        ).returncode
    except OSError:
        code = -1
    if code != 0:
        raise Stop([
            "서버에 필요한 것(FastAPI, uvicorn)을 설치하지 못했습니다.",
            "인터넷 연결을 확인한 뒤 다시 실행하세요.",
        ])
    INSTALLED.write_text(REQUIREMENTS.read_text(encoding="utf-8"), encoding="utf-8")
    result("준비했습니다.")
    return python


def run_server(python: Path, argv: List[str]) -> int:
    """가상환경의 Python으로 서버를 실행하고, 끝날 때까지 기다린다."""
    env = dict(os.environ)
    env["PATH"] = str(python.parent) + os.pathsep + env.get("PATH", "")
    env["VIRTUAL_ENV"] = str(VENV)
    env.pop("PYTHONHOME", None)
    process = subprocess.Popen([str(python), str(ROOT / "server.py"), *argv], cwd=ROOT, env=env)
    while True:
        try:
            return process.wait()
        except KeyboardInterrupt:
            # Ctrl+C는 서버도 함께 받는다. 서버가 닫힐 때까지 기다린다.
            continue


def main(argv: List[str]) -> int:
    if sys.version_info < MIN_PYTHON:
        say("Python %d.%d 이상이 필요합니다. 지금 버전: %s" % (MIN_PYTHON[0], MIN_PYTHON[1], sys.version.split()[0]))
        return 2
    try:
        python = prepare_environment()
    except Stop as stop:
        say()
        for line in stop.lines:
            say(line)
        return 2
    step(2, "리더보드 서버를 시작하는 중...")
    say()
    return run_server(python, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
