"""Print row counts of the collector database (used in the GitHub Actions log)."""
import sqlite3
import sys

con = sqlite3.connect(sys.argv[1])
q = {
    "events by source/status": "select source_id, status, count(*), min(event_date), max(event_date) from sport_event "
                               "group by 1, 2 order by 1, 2",
    "football fixtures by season": "select s.label, count(*) from fixture f join season s on s.id = f.season_id group by 1",
    "price observations": "select count(*) from price_observation",
    "team ratings": "select model, as_of, count(*) from team_rating group by 1, 2",
    "periods / stats / prices / athletes": "select (select count(*) from sport_event_period), (select count(*) from "
                                           "sport_event_stat), (select count(*) from sport_event_price), "
                                           "(select count(*) from athlete)",
    "reconciliation": "select kind, count(*) from reconciliation_log group by 1",
}
for title, sql in q.items():
    print(f"== {title}")
    try:
        for row in con.execute(sql):
            print("  ", *row)
    except sqlite3.Error as exc:
        print("  error:", exc)
