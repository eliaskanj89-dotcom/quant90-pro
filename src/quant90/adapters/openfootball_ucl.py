"""UEFA Champions League results from openfootball/champions-league (CC0, community maintained).

Results only: no odds, no statistics, no lineups. Reliability is 'community' and every fixture
keeps that source tag. FT fields store the 90-minute score; extra time and penalties go in
result_note. The repository is cloned with git into data/raw/openfootball/champions-league.
"""
from __future__ import annotations

import re
import subprocess
from datetime import date, datetime
from pathlib import Path

from quant90.adapters.base import Adapter, Health, ProviderBlocked, SourceMeta

REPO = "https://github.com/openfootball/champions-league"
MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
DATE_RE = re.compile(r"^\s+(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) ([A-Z][a-z]{2}) (\d{1,2})(?: (\d{4}))?\s*$")
MATCH_RE = re.compile(
    r"^\s+(?:(\d{1,2}:\d{2})\s+)?(?P<home>.+?) \((?P<hc>[A-Z]{3})\)\s+v\s+(?P<away>.+?) \((?P<ac>[A-Z]{3})\)\s+"
    r"(?:(?P<ph>\d+)-(?P<pa>\d+) pen\.\s+)?(?P<h>\d+)-(?P<a>\d+)(?P<aet> a\.e\.t\.)?\s*(?:\((?P<paren>[^)]*)\))?\s*$")
STAGE_RE = re.compile(r"^▪\s+(.+?)\s*$")


class OpenFootballUCL(Adapter):
    meta = SourceMeta(
        id="openfootball_ucl", name="openfootball champions-league", kind="community_dataset",
        licence="CC0-1.0 (public domain)", terms_status="approved", url=REPO, live_capable=False,
        notes="Community-maintained results and kick-off times. No odds or statistics.")

    def __init__(self, repo_dir: Path):
        self.dir = Path(repo_dir)

    def sync(self) -> str:
        if (self.dir / ".git").exists():
            cmd = ["git", "-C", str(self.dir), "pull", "--ff-only", "-q"]
        else:
            self.dir.parent.mkdir(parents=True, exist_ok=True)
            cmd = ["git", "clone", "-q", "--depth", "1", REPO, str(self.dir)]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)  # noqa: S603 (fixed args)
        if r.returncode != 0:
            raise ProviderBlocked(r.stderr.strip())
        return subprocess.run(["git", "-C", str(self.dir), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()

    def health(self) -> Health:
        ok = (self.dir / "README.md").exists()
        return Health(self.meta.id, "ok" if ok else "not_synced", detail=str(self.dir))

    def seasons(self) -> list[str]:
        return sorted(p.name for p in self.dir.glob("20??-??") if (p / "cl.txt").exists())

    @staticmethod
    def parse(text: str, season: str) -> list[dict]:
        start_year = int(season[:4])
        cur_date: date | None = None
        seen_spring = False
        stage = None
        out = []
        for line in text.splitlines():
            m = STAGE_RE.match(line)
            if m:
                stage = m.group(1)
                continue
            m = DATE_RE.match(line)
            if m:
                mon = MONTHS[m.group(1)]
                # Files list groups one after another, so dates are not monotonic: derive the year
                # from the season (Jul-Dec = start year, Jan-Jun = following year) unless explicit.
                if m.group(3):
                    year = int(m.group(3))
                elif mon < 7:
                    year, seen_spring = start_year + 1, True
                else:  # Jul-Dec; after spring knockout dates this is a delayed finish (e.g. Aug 2020)
                    year = start_year + 1 if seen_spring else start_year
                cur_date = date(year, mon, int(m.group(2)))
                continue
            m = MATCH_RE.match(line)
            if not m or cur_date is None:
                continue
            g = m.groupdict()
            h, a = int(g["h"]), int(g["a"])
            paren = [p.strip() for p in (g["paren"] or "").split(",") if p.strip()]
            note = None
            if g["aet"]:
                # (90-minute score, half-time score); a lone value is the 90-minute score
                ft90 = paren[0] if paren else None
                ht = paren[1] if len(paren) > 1 else None
                note = f"a.e.t. {h}-{a}" + (f"; pens {g['ph']}-{g['pa']}" if g["ph"] else "")
                if ft90 is None:
                    continue
                h, a = (int(x) for x in ft90.split("-"))
            else:
                ht = paren[0] if paren else None
            hthg, htag = (int(x) for x in ht.split("-")) if ht else (None, None)
            out.append({"match_date": cur_date, "kickoff_local": m.group(1), "stage": stage,
                        "home": g["home"].strip(), "home_country": g["hc"], "away": g["away"].strip(),
                        "away_country": g["ac"], "fthg": h, "ftag": a, "hthg": hthg, "htag": htag,
                        "result_note": note})
        return out

    def load(self, season_dir: str) -> list[dict]:
        return self.parse((self.dir / season_dir / "cl.txt").read_text(encoding="utf-8"), season_dir)
