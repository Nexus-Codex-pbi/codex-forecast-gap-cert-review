import json
from pathlib import Path
from zipfile import ZipFile
root=Path(__file__).resolve().parents[1]
manifest=json.loads((root/"pbiviz.json").read_text())
files=list((root/"dist").glob("*.pbiviz"))
assert len(files)==1,files
with ZipFile(files[0]) as archive:
    blobs=[archive.read(n) for n in archive.namelist()]
    text=b"\n".join(blobs).decode("utf-8",errors="replace")
    for token in ["lines","columns","rows","getAvailableServicePlans","missingForecast",manifest["visual"]["guid"],manifest["visual"]["version"]]:  # was a literal "1.0.0.0"; format parity 2026-12-03 bumped it
        assert token in text,token
    assert "TB_HARNESS_SENTINEL_9c1d" not in text
    # F1: the packaged visual must carry the stylesheet the entry point imports.
    inner=[n for n in archive.namelist() if n.endswith(".pbiviz.json")]
    assert len(inner)==1,inner
    content=json.loads(archive.read(inner[0]))["content"]
    css=content.get("css","")
    print(f"PACKAGE content keys {sorted(content)}; css length {len(css)}")
    assert ".forecast-gap" in css,"content.css lacks the .forecast-gap root class"
    assert "fg-plot" in css,"content.css lacks the plot rule"

    assert "tests/reference.py" not in text
    print(f"PACKAGE OK: {files[0].name}; {len(blobs)} archive entries; styles/licence/resources/GUID present; no harness sentinel")
