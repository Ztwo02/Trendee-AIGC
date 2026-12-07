"""Write a complete GEO bundle to a new directory."""

from pathlib import Path
from tempfile import TemporaryDirectory


def write_artifacts(output: Path, artifacts: dict[str, str]) -> None:
    if output.exists():
        raise FileExistsError(f"Output directory already exists: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent, prefix=".trendee-") as temporary:
        bundle = Path(temporary) / "bundle"
        bundle.mkdir()
        for name, value in artifacts.items():
            (bundle / name).write_text(value, encoding="utf-8", newline="\n")
        bundle.rename(output)
