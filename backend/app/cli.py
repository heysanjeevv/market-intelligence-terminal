"""CLI helpers. Secrets are read from a hidden prompt and written to the OS keychain only.

    python -m app.cli set-secret kite_api_key
    python -m app.cli set-secret kite_access_token
    python -m app.cli import-fundamentals path/to/file.json
    python -m app.cli import-constituents path/to/ind_nifty50list.csv
"""
from __future__ import annotations

import getpass
import json
import sys

from .config import load_settings
from .db import Store
from .fundamentals.service import validate
from .security import set_secret
from .universe import import_constituents_csv


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd, arg = argv[0], argv[1]
    if cmd == "set-secret":
        set_secret(arg, getpass.getpass(f"{arg}: "))
        print(f"stored '{arg}' in the OS keychain")
    elif cmd == "import-fundamentals":
        payload = json.load(open(arg))
        errs = validate(payload)
        if errs:
            print("\n".join(errs))
            return 1
        Store(load_settings().db_path).save_fundamentals(payload["symbol"], payload, "cli import")
        print(f"imported {payload['symbol']} ({len(payload['annual'])} annual periods)")
    elif cmd == "import-constituents":
        rows = import_constituents_csv(open(arg).read())
        Store(load_settings().db_path).set_setting("nifty50_constituents", rows)
        print(f"stored {len(rows)} constituents; restart the service to use them")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
