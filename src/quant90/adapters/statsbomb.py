"""StatsBomb open data (matches and lineups) via a sparse git checkout.

Licence: StatsBomb Public Data User Agreement. Research use; no redistribution; no commercial
exploitation; publications must credit StatsBomb with its logo. Raw files are never committed.
Coverage is selective (e.g. full 2015/16 seasons for several leagues; Barcelona-only La Liga
seasons; Champions League finals only).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from quant90.adapters.base import Adapter, Health, ProviderBlocked, SourceMeta

REPO = "https://github.com/hudl/open-data"
# StatsBomb competition id -> QUANT90 competition code
COMPETITIONS = {2: "E0", 11: "SP1", 9: "D1", 12: "I1", 7: "F1", 16: "UCL"}


class StatsBombOpenData(Adapter):
    meta = SourceMeta(
        id="statsbomb_open", name="StatsBomb open data", kind="dataset",
        licence="StatsBomb Public Data User Agreement: research use, no redistribution, no commercial use, credit with StatsBomb logo",
        terms_status="approved", url=REPO, live_capable=False,
        notes="Event-level data for selected matches. QUANT90 MVP ingests matches and lineups; events (xG) are not yet ingested.")

    def __init__(self, repo_dir: Path):
        self.dir = Path(repo_dir)

    def sync(self) -> str:
        if not (self.dir / ".git").exists():
            self.dir.parent.mkdir(parents=True, exist_ok=True)
            r = subprocess.run(["git", "clone", "-q", "--depth", "1", "--filter=blob:none", "--sparse", REPO, str(self.dir)],
                               capture_output=True, text=True, timeout=600)  # noqa: S603
            if r.returncode != 0:
                raise ProviderBlocked(r.stderr.strip())
        patterns = ["/data/competitions.json", "/LICENSE.pdf", "/README.md"] + [f"/data/matches/{c}/" for c in COMPETITIONS]
        subprocess.run(["git", "-C", str(self.dir), "sparse-checkout", "set", "--no-cone", *patterns], check=True, timeout=600)  # noqa: S603
        ids = [m["match_id"] for m, _ in self.matches()]
        patterns += [f"/data/lineups/{i}.json" for i in ids]
        subprocess.run(["git", "-C", str(self.dir), "sparse-checkout", "set", "--no-cone", "--stdin"],
                       input="\n".join(patterns), text=True, check=True, timeout=1200)  # noqa: S603
        return subprocess.run(["git", "-C", str(self.dir), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    def health(self) -> Health:
        ok = (self.dir / "data" / "competitions.json").exists()
        return Health(self.meta.id, "ok" if ok else "not_synced", detail=str(self.dir))

    def matches(self):
        for comp_id, code in COMPETITIONS.items():
            for f in sorted((self.dir / "data" / "matches" / str(comp_id)).glob("*.json")):
                for m in json.loads(f.read_text(encoding="utf-8")):
                    yield m, code

    def lineups(self, match_id: int) -> list[dict] | None:
        f = self.dir / "data" / "lineups" / f"{match_id}.json"
        if not f.exists():
            return None
        return json.loads(f.read_text(encoding="utf-8"))

    def commit(self) -> str | None:
        r = subprocess.run(["git", "-C", str(self.dir), "rev-parse", "HEAD"], capture_output=True, text=True)
        return r.stdout.strip() or None
