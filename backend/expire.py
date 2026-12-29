import sqlite3
from pathlib import Path

db_path = Path("data/archon.db")
backup_path = Path("data/archon-before-expiry-test.db")

conn = sqlite3.connect(db_path)

# Create a consistent SQLite backup
backup = sqlite3.connect(backup_path)
conn.backup(backup)
backup.close()

print("Database backup created:", backup_path)

# Find the temporary test device
device = conn.execute(
    "SELECT id, name, expires_at FROM devices WHERE name = ?",
    ("test-expiry",)
).fetchone()

if device is None:
    raise Exception("test-expiry device not found")

print("Device found:", device)

# Expire only this device
cursor = conn.execute(
    "UPDATE devices SET expires_at = ? WHERE id = ?",
    ("2020-01-01T00:00:00.000Z", device[0])
)

conn.commit()

print("Rows changed:", cursor.rowcount)

conn.close()