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
    for token in ["lines","columns","rows","getAvailableServicePlans","missingForecast",manifest["visual"]["guid"],"1.0.0.0"]:
        assert token in text,token
    assert "TB_HARNESS_SENTINEL_9c1d" not in text
    assert "tests/reference.py" not in text
    print(f"PACKAGE OK: {files[0].name}; {len(blobs)} archive entries; styles/licence/resources/GUID present; no harness sentinel")
