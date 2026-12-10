"""Football-Data.co.uk historical CSV adapter.

Files are cached under data/raw/football_data_uk/{DIV}_{SSSS}.csv with a MANIFEST.csv that
records the original URL and SHA-256. Loading verifies every checksum.

Price phases, per the provider's notes:
- pre-closing columns (e.g. PSH, B365H, AvgH) are a snapshot taken before the match
  (typically Friday afternoon for weekend games, Tuesday afternoon for midweek). They are NOT
  true opening prices, so they are stored with phase 'pre_match_snapshot' and no exact time.
- closing columns (e.g. PSCH, B365CH, AvgCH) are collected as close to kick-off as possible.
"""
from __future__ import annotations

import csv
import hashlib
import io
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from quant90.adapters.base import Adapter, Health, ProviderBlocked, SourceMeta

BASE_URL = "https://www.football-data.co.uk/mmz4281/{season}/{div}.csv"
DIVISIONS = {"E0": ("Premier League", "England"), "SP1": ("La Liga", "Spain"), "D1": ("Bundesliga", "Germany"),
             "I1": ("Serie A", "Italy"), "F1": ("Ligue 1", "France")}

PRE = "pre_match_snapshot"
CLOSE = "closing"
CAPTURE_NOTE = {PRE: "Football-Data.co.uk pre-closing snapshot (no exact timestamp published)",
                CLOSE: "Football-Data.co.uk closing price (collected as close to kick-off as possible; no exact timestamp)"}


@dataclass(frozen=True)
class PriceSpec:
    bookmaker: str
    market_key: str
    columns: tuple[tuple[str, str], ...]  # (selection, column)
    phase: str
    line_col: str | None = None


def _specs() -> list[PriceSpec]:
    s: list[PriceSpec] = []
    one_x_two = [("pinnacle", "PS", "PSC"), ("bet365", "B365", "B365C"), ("market_avg", "Avg", "AvgC"),
                 ("market_max", "Max", "MaxC"), ("market_avg", "BbAv", None), ("market_max", "BbMx", None),
                 ("william_hill", "WH", "WHC"), ("bwin", "BW", "BWC")]
    for bm, pre, close in one_x_two:
        s.append(PriceSpec(bm, "FT:1X2", (("H", pre + "H"), ("D", pre + "D"), ("A", pre + "A")), PRE))
        if close:
            s.append(PriceSpec(bm, "FT:1X2", (("H", close + "H"), ("D", close + "D"), ("A", close + "A")), CLOSE))
    for bm, pre, close in [("pinnacle", "P", "PC"), ("bet365", "B365", "B365C"), ("market_avg", "Avg", "AvgC"),
                           ("market_max", "Max", "MaxC"), ("market_avg", "BbAv", None), ("market_max", "BbMx", None)]:
        s.append(PriceSpec(bm, "FT:TOTAL:2.5", (("over", pre + ">2.5"), ("under", pre + "<2.5")), PRE))
        if close:
            s.append(PriceSpec(bm, "FT:TOTAL:2.5", (("over", close + ">2.5"), ("under", close + "<2.5")), CLOSE))
    for bm, pre, close in [("pinnacle", "PAH", "PCAH"), ("bet365", "B365AH", "B365CAH"),
                           ("market_avg", "AvgAH", "AvgCAH"), ("market_max", "MaxAH", "MaxCAH")]:
        s.append(PriceSpec(bm, "FT:AH", (("home", pre + "H"), ("away", pre + "A")), PRE, "AHh"))
        s.append(PriceSpec(bm, "FT:AH", (("home", close + "H"), ("away", close + "A")), CLOSE, "AHCh"))
    s.append(PriceSpec("market_avg", "FT:AH", (("home", "BbAvAHH"), ("away", "BbAvAHA")), PRE, "BbAHh"))
    return s


PRICE_SPECS = _specs()


def season_code(start_year: int) -> str:
    return f"{start_year % 100:02d}{(start_year + 1) % 100:02d}"


def season_label(code: str) -> str:
    y = int(code[:2])
    start = 1900 + y if y >= 90 else 2000 + y
    return f"{start}/{(start + 1) % 100:02d}"


class FootballDataUK(Adapter):
    meta = SourceMeta(
        id="football_data_uk", name="Football-Data.co.uk", kind="dataset",
        licence="Free to use; attribution to Football-Data.co.uk. Raw files are not redistributed by QUANT90.",
        terms_status="approved", url="https://www.football-data.co.uk", live_capable=False,
        notes="Historical results, match statistics and bookmaker prices. Updated weekly; not a live feed.")

    def __init__(self, cache_dir: Path):
        self.dir = Path(cache_dir)
        self.manifest_path = self.dir / "MANIFEST.csv"

    # ------------------------------------------------------------ acquisition
    def manifest(self) -> list[dict]:
        if not self.manifest_path.exists():
            return []
        return list(csv.DictReader(self.manifest_path.open()))

    def download(self, div: str, code: str, timeout: int = 30) -> Path:
        """Fetch one season from the original site and add it to the manifest."""
        url = BASE_URL.format(season=code, div=div)
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 (fixed https host)
                body = r.read()
        except Exception as exc:  # network policy, 403, timeout
            raise ProviderBlocked(f"{url}: {exc}") from exc
        path = self.dir / f"{div}_{code}.csv"
        self.dir.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
        rows = [r for r in self.manifest() if r["file"] != path.name]
        rows.append({"file": path.name, "source_url": url, "sha256": hashlib.sha256(body).hexdigest(),
                     "bytes": str(len(body)), "verified_against_source_at": "downloaded directly"})
        with self.manifest_path.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        return path

    def health(self) -> Health:
        try:
            urllib.request.urlopen("https://www.football-data.co.uk/", timeout=10)  # noqa: S310
            status, detail = "ok", "site reachable"
        except Exception as exc:
            status, detail = "blocked", f"site not reachable from this environment: {exc}"
        return Health(self.meta.id, status, detail=detail, extra={"cached_files": len(self.manifest())})

    # ------------------------------------------------------------ parsing
    def files(self, divisions=tuple(DIVISIONS)) -> list[tuple[str, str, Path, str]]:
        out = []
        for row in self.manifest():
            div, code = Path(row["file"]).stem.split("_")
            if div in divisions:
                out.append((div, code, self.dir / row["file"], row["sha256"]))
        return sorted(out)

    @staticmethod
    def read(path: Path, expected_sha: str | None = None) -> pd.DataFrame:
        raw = path.read_bytes()
        if expected_sha and hashlib.sha256(raw).hexdigest() != expected_sha:
            raise ValueError(f"checksum mismatch: {path.name}")
        df = FootballDataUK.parse(raw)
        df = df.dropna(subset=["HomeTeam", "AwayTeam", "FTHG", "FTAG"]).copy()
        df["match_date"] = pd.to_datetime(df["Date"], dayfirst=True, format="mixed").dt.date
        return df

    @staticmethod
    def parse(raw: bytes) -> pd.DataFrame:
        """Parse a Football-Data CSV without silently dropping rows.

        Some 2002/03-2004/05 files carry rows with more cells than the header (868 rows across nine
        files in the 2026-12-10 download). Those extra cells were all empty, so they are trimmed. A row
        whose extra cells hold data would be ambiguous (columns shifted), so it raises instead of being
        guessed or skipped. Empty header cells and a UTF-8 BOM on the first header are cleaned.
        """
        text = raw.decode("latin-1")
        rows = list(csv.reader(io.StringIO(text)))
        if not rows:
            return pd.DataFrame()
        header = [h.strip() for h in rows[0]]
        header[0] = header[0].replace("\u00ef\u00bb\u00bf", "").lstrip("\ufeff")
        width = len(header)
        body = []
        for i, r in enumerate(rows[1:], start=2):
            if len(r) > width:
                if any(c.strip() for c in r[width:]):
                    raise ValueError(f"line {i}: {len(r)} cells for {width} headers with non-empty extras")
                r = r[:width]
            elif len(r) < width:
                r = r + [""] * (width - len(r))
            body.append(r)
        keep = [j for j, h in enumerate(header) if h]
        df = pd.DataFrame([[r[j] for j in keep] for r in body], columns=[header[j] for j in keep])
        df = df.replace("", np.nan)
        for c in ("FTHG", "FTAG", "HTHG", "HTAG"):
            if c in df:
                df[c] = pd.to_numeric(df[c], errors="coerce")
        return df

    @staticmethod
    def price_rows(row: pd.Series) -> list[dict]:
        out = []
        for spec in PRICE_SPECS:
            vals = []
            for sel, col in spec.columns:
                v = row.get(col)
                try:
                    v = float(v)
                except (TypeError, ValueError):
                    v = np.nan
                vals.append((sel, col, v))
            if not all(np.isfinite(v) and v > 1.0 for _, _, v in vals):
                continue  # incomplete market: treated as missing, never filled
            line = None
            key = spec.market_key
            if spec.line_col:
                try:
                    line = float(row.get(spec.line_col))
                except (TypeError, ValueError):
                    continue
                if not np.isfinite(line):
                    continue
                key = f"FT:AH:{line:g}"  # line applies to the home side
            for sel, col, v in vals:
                out.append({"bookmaker_id": spec.bookmaker, "market_key": key, "selection": sel,
                            "line": line, "odds_decimal": v, "odds_raw": str(row.get(col)),
                            "phase": spec.phase, "capture_note": CAPTURE_NOTE[spec.phase], "column": col})
        # one row per (bookmaker, market, selection, phase): the first spec wins (e.g. Avg over BbAv)
        seen, dedup = set(), []
        for r in out:
            k = (r["bookmaker_id"], r["market_key"], r["selection"], r["phase"])
            if k not in seen:
                seen.add(k)
                dedup.append(r)
        return dedup
