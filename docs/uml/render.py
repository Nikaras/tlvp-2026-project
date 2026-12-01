"""Εξαγωγή όλων των docs/uml/*.puml σε PNG και SVG μέσω Kroki."""
from pathlib import Path
from urllib.request import Request, urlopen

UML_DIR = Path(__file__).parent
OUT_DIR = UML_DIR / "img"
OUT_DIR.mkdir(exist_ok=True)


def render(puml_path: Path, fmt: str) -> None:
    data = puml_path.read_text(encoding="utf-8").encode("utf-8")
    req = Request(
        f"https://kroki.io/plantuml/{fmt}",
        data=data,
        headers={"Content-Type": "text/plain; charset=utf-8", "User-Agent": "tlvp-uml-renderer"},
        method="POST",
    )
    with urlopen(req, timeout=30) as resp:
        out_file = OUT_DIR / f"{puml_path.stem}.{fmt}"
        out_file.write_bytes(resp.read())
        print(f"OK -> {out_file.relative_to(UML_DIR.parent.parent)}")


def main() -> None:
    for puml in sorted(UML_DIR.glob("*.puml")):
        for fmt in ("png", "svg"):
            render(puml, fmt)


if __name__ == "__main__":
    main()