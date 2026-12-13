import json
from pathlib import Path

from ebbflow.main import create_app
from ebbflow.openapi_export import main


def test_export_writes_sorted_pretty_json(tmp_path: Path) -> None:
    out = tmp_path / "s.json"
    main(str(out))
    text = out.read_text(encoding="utf-8")
    assert text.endswith("\n")
    assert text == json.dumps(create_app().openapi(), indent=2, sort_keys=True) + "\n"
    assert "HealthResponse" in json.loads(text)["components"]["schemas"]
