import csv
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from sqlite3 import Connection

from ...domain.policy import PART_SIZE


def read_ids(paths):
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as file:
            reader = csv.DictReader(file)
            if "id" not in (reader.fieldnames or []):
                raise ValueError(f"{path} needs an id column")
            for row in reader:
                yield (int(row["id"]),)


def publish(db, directory, part):
    # SQLite commits first. A crash before rename leaves a recoverable batch.
    path = directory / f"products-{part:04}.json"
    temporary = path.with_suffix(".json.tmp")
    first = (part - 1) * PART_SIZE
    rows = db.execute("""
        SELECT payload FROM result WHERE seq > ? AND seq <= ? ORDER BY seq
    """, (first, first + PART_SIZE))
    with temporary.open("w", encoding="utf-8") as file:
        file.write("[\n")
        file.write(",\n".join(payload for (payload,) in rows))
        file.write("\n]\n")
        file.flush()
        os.fsync(file.fileno())
    temporary.replace(path)
    print(f"Published {path}", flush=True)


def write_errors(db, directory):
    temporary = directory / "errors.csv.tmp"
    with temporary.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "error"])
        writer.writerows(db.execute("SELECT id,error FROM result WHERE error IS NOT NULL"))
    temporary.replace(directory / "errors.csv")


@dataclass
class FileExport:
    db: Connection
    output: Path
    storage: Path

    @property
    def directory(self):
        return self.output / "products"

    def exists(self, part):
        return (self.directory / f"products-{part:04}.json").exists()

    def publish(self, part):
        publish(self.db, self.directory, part)

    def write_errors(self):
        write_errors(self.db, self.output)

    def space_available(self):
        return min(shutil.disk_usage(d).free for d in (self.output, self.storage)) >= 256 * 1024**2
