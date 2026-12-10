"""MCP tool envelopes on a tiny synthetic database (test fixture only)."""
import hashlib

from quant90.ingest.pipeline import Ingestor
from quant90.mcp_server import tools as T
from test_ingest_coverage import CSV


def _db(session, tmp_path):
    d = tmp_path / "raw" / "football_data_uk"
    d.mkdir(parents=True)
    (d / "E0_2021.csv").write_text(CSV)
    sha = hashlib.sha256(CSV.encode()).hexdigest()
    (d / "MANIFEST.csv").write_text(f"file,source_url,sha256,bytes,verified_against_source_at\nE0_2021.csv,x,{sha},1,t\n")
    ing = Ingestor(session, tmp_path)
    ing.seed()
    ing.football_data()
    ing.splits_missing()
    session.commit()


def test_envelopes(session, tmp_path):
    _db(session, tmp_path)
    f = T.get_fixtures(session, "E0")
    assert f["data"]["count"] == 2 and f["sources"][0]["provider"] == "football_data_uk"
    assert f["mode"] == "research_paper_testing_only" and f["is_demo"] is False
    fid = [x for x in f["data"]["fixtures"] if x["home"] == "Alpha"][0]["fixture_id"]
    m = T.get_match(session, fid)["data"]
    assert m["betting_splits"]["status"] == "missing"
    close = [d for d in m["market_1x2"] if d["phase"] == "closing"][0]
    assert abs(sum(close["fair_probs_power"].values()) - 1) < 1e-6
    assert T.get_h2h(session, "Alpha", "Beta")["data"]["summary"] == {"a_wins": 1, "draws": 1, "b_wins": 0}
    assert T.get_team_stats(session, "Alpha")["data"]["by_season"][0]["points"] == 4
    assert T.get_match(session, "nope")["errors"]
    assert T.evaluate_hypothesis(session, "unknown")["errors"]
    assert T.run_model(session, "Alpha", "Beta", "E0")["errors"]  # far too little data: abstains, no number invented
