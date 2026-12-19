"""Single-command launcher for the SolarAgent AI SaaS Web Platform."""

from __future__ import annotations

import webbrowser
from threading import Timer

import uvicorn


def main() -> None:
    url = "http://127.0.0.1:8000"
    print(f"\n☀️  SolarAgent AI PRO başlatılıyor -> {url}\n")
    Timer(1.2, lambda: webbrowser.open(url)).start()
    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    main()
