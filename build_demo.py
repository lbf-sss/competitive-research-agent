"""Export a static demo from the four checked-in research examples."""

import argparse
import json
from pathlib import Path
from shutil import copyfile

from checks import CHECKS, INTERVENTIONS
from run_research import ROOT
from serve import EXAMPLES


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def build(output):
    output.mkdir(parents=True, exist_ok=True)
    (output / ".nojekyll").touch()
    for name in ("app.css", "app.js", "demo.js"):
        copyfile(ROOT / "web" / name, output / name)
    html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
    marker = "<!-- demo-script -->"
    if html.count(marker) != 1:
        raise ValueError("Missing static demo entry point.")
    (output / "index.html").write_text(
        html.replace(marker, '<script src="demo.js" defer></script>'), encoding="utf-8"
    )

    data = output / "data"
    for run_id in EXAMPLES:
        source = ROOT / "examples" / run_id
        target = data / run_id
        target.mkdir(parents=True, exist_ok=True)
        audit = json.loads((source / "run-v3.json").read_text(encoding="utf-8"))
        view = {field: audit[field] for field in ("source_records", "validated", "refresh")}
        view["usage_count"] = len(audit["usage"])
        changes = (source / "changes.md").read_text(encoding="utf-8")
        write_json(target / "view.json", {"audit": view, "changes": changes})
        for name in ("research-v3.md", "changes.md"):
            copyfile(source / name, target / name)
        if run_id == "baseline":
            baseline_sources = audit["source_records"]

    write_json(data / "bootstrap.json", {
        "runs": [{"id": key, "name": name} for key, name in EXAMPLES.items()],
        "checks": [{"id": check.id, "subject": check.subject, "dimension": check.dimension,
                    "sources": check.sources} for check in CHECKS],
        "interventions": INTERVENTIONS,
        "sources": baseline_sources,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    build(parser.parse_args().output)
