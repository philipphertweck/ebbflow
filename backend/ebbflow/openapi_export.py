"""Write the OpenAPI schema to a file: python -m ebbflow.openapi_export <path>."""

import json
import sys
from pathlib import Path

from ebbflow.main import create_app


def main(path: str) -> None:
    schema = create_app().openapi()
    Path(path).write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
