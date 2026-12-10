"""End-to-end ingest + coverage on a tiny synthetic Football-Data file (test fixture, not real data)."""
import hashlib

from quant90.ingest.pipeline import Ingestor
from quant90.reporting.coverage import coverage_matrix
from quant90.storage.db import Fixture, PriceObservation, SplitsCoverage

CSV = ("Div,Date,Time,HomeTeam,AwayTeam,FTHG,FTAG,HTHG,HTAG,Referee,HS,AS,HST,AST,HC,AC,HF,AF,HY,AY,HR,AR,"
       "PSH,PSD,PSA,PSCH,PSCD,PSCA\n"
       "E0,14/08/2020,15:00,Alpha,Beta,2,1,1,0,Ref,10,8,5,3,6,4,10,12,1,2,0,0,2.0,3.5,4.0,1.9,3.6,4.2\n"
       "E0,15/08/2020,15:00,Beta,Alpha,0,0,0,0,Ref,7,9,2,4,3,5,11,9,2,1,0,0,2.5,3.2,3.0,,,\n")


def test_ingest_and_coverage(session, tmp_path):
    d = tmp_path / "raw" / "football_data_uk"
    d.mkdir(parents=True)
    (d / "E0_2021.csv").write_text(CSV)
    sha = hashlib.sha256(CSV.encode()).hexdigest()
    (d / "MANIFEST.csv").write_text(f"file,source_url,sha256,bytes,verified_against_source_at\nE0_2021.csv,x,{sha},1,test\n")
    ing = Ingestor(session, tmp_path)
    ing.seed()
    run = ing.football_data()
    assert run.status == "ok" and run.rows_written == 2
    again = ing.football_data()
    assert again.rows_written == 0  # idempotent
    assert ing.splits_missing() == 1
    session.commit()
    assert session.query(Fixture).count() == 2
    closes = session.query(PriceObservation).filter_by(phase="closing").all()
    assert len(closes) == 3 and all(p.captured_at is None and p.capture_note for p in closes)
    assert session.query(SplitsCoverage).one().status == "missing"
    m = coverage_matrix(session).iloc[0]
    assert m["results"] == "full" and m["odds:pinnacle:FT:1X2:closing"] == "partial"
    assert m["splits"] == "missing" and m["live_scores"] == "not_configured"
