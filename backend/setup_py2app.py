import os
from setuptools import setup
HERE = os.getcwd()
setup(
    app=["desktop_app.py"],
    name="Market Terminal",
    data_files=[("desktop/dist", [os.path.join("../desktop/dist", f) for f in os.listdir("../desktop/dist") if os.path.isfile(os.path.join("../desktop/dist", f))]),
                ("desktop/dist/assets", [os.path.join("../desktop/dist/assets", f) for f in os.listdir("../desktop/dist/assets")])],
    options={"py2app": {
        "packages": ["app", "uvicorn", "fastapi", "starlette", "pydantic", "numpy", "httpx", "feedparser", "keyring", "websockets",
                     "defusedxml", "openpyxl", "anyio", "h11", "dotenv"],
        "includes": ["AppKit", "Foundation", "WebKit", "objc", "PyObjCTools"],
        "strip": False, "arch": "arm64",
        "plist": {"CFBundleIdentifier": "in.marketintel.terminal.app", "LSUIElement": True, "CFBundleName": "Market Terminal"},
    }},
)
