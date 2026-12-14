"""Generate a publishable Python SBOM from the locked workspace environment."""

import json
import subprocess
from pathlib import Path
from urllib.parse import urlsplit


def main() -> None:
    generated = subprocess.check_output(
        ["cyclonedx-py", "environment", "--output-reproducible"],
        text=True,
    )
    document = json.loads(generated)
    for component in document["components"]:
        if references := component.get("externalReferences"):
            # PEP 610 records editable installs with the machine's absolute checkout path.
            public = [reference for reference in references if urlsplit(reference["url"]).scheme != "file"]
            if public:
                component["externalReferences"] = public
            else:
                del component["externalReferences"]
    Path("sbom.python.cdx.json").write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
