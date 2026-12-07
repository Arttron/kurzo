"""Knowledge-base file store: originals and Markdown representations."""

from pathlib import Path

from kit.convert import to_markdown


class KbStore:
    """Manages document originals and their Markdown conversions on disk."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.originals = self.root / 'originals'
        self.md_dir = self.root / 'md'
        self.originals.mkdir(parents=True, exist_ok=True)
        self.md_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def safe_name(name: str) -> str:
        n = Path(name).name
        if not n or n.startswith('.') or '/' in n or '\\' in n:
            raise ValueError('Bad document name')
        return n

    def md_path(self, name: str) -> Path:
        name = self.safe_name(name)
        if name.lower().endswith('.md'):
            return self.md_dir / name
        return self.md_dir / (name + '.md')

    def add(self, src: Path, build) -> str:
        name = self.safe_name(src.name)
        md = to_markdown(src, build)  # ValueError propagates, nothing written
        suffix = src.suffix.lower()
        if suffix != '.md':
            (self.originals / name).write_bytes(src.read_bytes())
        self.md_path(name).write_text(md, encoding='utf-8')
        return md

    def read(self, name: str) -> str:
        p = self.md_path(name)
        if not p.exists():
            raise FileNotFoundError(name)
        return p.read_text(encoding='utf-8')

    def write(self, name: str, md: str) -> None:
        p = self.md_path(name)
        if not p.exists():
            raise FileNotFoundError(name)
        p.write_text(md, encoding='utf-8')

    def delete(self, name: str) -> bool:
        md = self.md_path(name)
        orig = self.originals / self.safe_name(name)
        removed = False
        if md.exists():
            md.unlink()
            removed = True
        if orig.exists():
            orig.unlink()
            removed = True
        return removed

    def list(self) -> list[dict]:
        results: list[dict] = []
        if not self.md_dir.exists():
            return results
        for p in sorted(self.md_dir.iterdir(), key=lambda x: x.name):
            if not p.name.lower().endswith('.md'):
                continue
            name = p.name
            # Resolve original name: if stripping '.md' yields an existing original, use it
            bare = name[:-3]  # strip '.md'
            if (self.originals / bare).exists():
                name = bare
            results.append({
                'name': name,
                'size': p.stat().st_size,
                'updated': p.stat().st_mtime,
                'has_original': (self.originals / (bare if (self.originals / bare).exists() else name)).exists(),
            })
        return results
