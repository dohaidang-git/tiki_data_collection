import json
from sqlite3 import Connection
from dataclasses import dataclass


def prepare_partition(db, version, previous):
    # Keep ownership fixed across restarts, regardless of how fast each job runs.
    plan = previous.parent / "handoff.json"
    db.execute("CREATE TEMP TABLE handoff(id INTEGER PRIMARY KEY)")
    if plan.exists():
        assigned = json.loads(plan.read_text())
        if not isinstance(assigned, list) or any(type(i) is not int for i in assigned):
            raise ValueError("Invalid V2 to V1 handoff")
        db.executemany("INSERT INTO handoff VALUES (?)", ((i,) for i in assigned))
    db.execute("""
        DELETE FROM input
        WHERE (position % 2 = 1 OR id IN (SELECT id FROM handoff)) != ?
    """, (version == "v1",))
    # Exclude historical results from the peer as well as our own checkpoint.
    peer = previous.parent / ("v2" if version == "v1" else "v1") / "checkpoint.sqlite3"
    if peer.is_file():
        db.commit()
        db.execute("ATTACH DATABASE ? AS peer", (peer.resolve().as_uri() + "?mode=ro",))
        try:
            db.execute("""
                DELETE FROM input
                WHERE id IN (
                    SELECT id FROM peer.result
                    WHERE payload IS NOT NULL OR error IN
                        ('HTTP 500','HTTP 404','curl: (22) The requested URL returned error: 404')
                )
            """)
            db.commit()
        finally:
            db.execute("DETACH DATABASE peer")
    if not previous.is_file() or db.execute("SELECT 1 FROM result LIMIT 1").fetchone():
        return
    db.commit()
    db.execute("ATTACH DATABASE ? AS old", (previous.resolve().as_uri() + "?mode=ro",))
    try:
        columns = {row[1] for row in db.execute("PRAGMA old.table_info(result)")}
        source = "r.source" if "source" in columns else "NULL"
        # Preserve the original source. Renumber successes densely inside this partition.
        db.execute(f"""
            INSERT INTO result(id, payload, error, source, seq)
            SELECT r.id, r.payload, r.error, {source},
                   CASE WHEN r.payload IS NOT NULL THEN
                       row_number() OVER (PARTITION BY r.payload IS NULL ORDER BY i.position)
                   END
            FROM old.result r JOIN input i ON r.id = i.id
            WHERE r.payload IS NOT NULL OR r.error IN
                ('HTTP 500','HTTP 404','curl: (22) The requested URL returned error: 404')
        """)
        db.commit()
    finally:
        db.execute("DETACH DATABASE old")


@dataclass
class SQLiteCheckpoint:
    db: Connection

    def saved(self):
        return self.db.execute("SELECT coalesce(max(seq),0) FROM result").fetchone()[0]

    def record(self, product_id, payload, error, seq, endpoint):
        self.db.execute("""
            INSERT INTO result(id,payload,error,seq,source) VALUES (?,?,?,?,?)
            ON CONFLICT(id) DO UPDATE SET payload=excluded.payload,
                error=excluded.error,seq=excluded.seq,source=excluded.source
            WHERE result.seq IS NULL
        """, (product_id, payload, error, seq, endpoint))

    def commit(self):
        self.db.commit()

    def totals(self):
        return self.db.execute("""
            SELECT source, count(*), count(payload)
            FROM result JOIN input USING(id) GROUP BY source
        """)

    def has_errors(self):
        return bool(self.db.execute("SELECT EXISTS(SELECT 1 FROM result WHERE error IS NOT NULL)").fetchone()[0])


def initialize(db, wal, ids, partition, prepare, previous):
    if wal:
        db.execute("PRAGMA journal_mode=WAL").fetchone()
    db.execute("CREATE TABLE IF NOT EXISTS result(id INTEGER PRIMARY KEY, payload TEXT, error TEXT)")
    columns = {row[1] for row in db.execute("PRAGMA table_info(result)")}
    if "source" not in columns:
        db.execute("ALTER TABLE result ADD COLUMN source TEXT")
    if "seq" not in columns:
        db.execute("ALTER TABLE result ADD COLUMN seq INTEGER")
        db.execute("""
            WITH numbered AS MATERIALIZED (
                SELECT id, row_number() OVER (ORDER BY id) AS n
                FROM result WHERE payload IS NOT NULL
            )
            UPDATE result SET seq=numbered.n FROM numbered WHERE result.id=numbered.id
        """)
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS result_seq ON result(seq)")
    db.execute("CREATE TEMP TABLE input(position INTEGER PRIMARY KEY, id INTEGER UNIQUE)")
    db.executemany("INSERT OR IGNORE INTO input(id) VALUES (?)",
                   ids)
    if partition:
        prepare(db, partition, previous)
    db.execute("""
        CREATE TEMP TABLE work AS
        SELECT id, position FROM input LEFT JOIN result USING(id)
        WHERE payload IS NULL AND coalesce(error,'') NOT IN
            ('HTTP 500','HTTP 404','curl: (22) The requested URL returned error: 404')
        ORDER BY position
    """)
    db.commit()
    total = db.execute("SELECT count(*) FROM input").fetchone()[0]
    todo = db.execute("SELECT count(*) FROM work").fetchone()[0]
    return total, todo
