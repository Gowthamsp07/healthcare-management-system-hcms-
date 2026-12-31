import json
import os
from pathlib import Path
import shutil
import sqlite3

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
with open(os.path.join(ROOT, 'config.json'), encoding='utf-8') as data_file:
    config = json.load(data_file)

bundled_database_path = os.path.join(ROOT, config['database'])
database_path = os.environ.get('DATABASE_PATH') or bundled_database_path
if os.getenv('VERCEL') and not os.getenv('DATABASE_PATH'):
    database_path = '/tmp/gm-care-demo.db'
    if not os.path.exists(database_path):
        shutil.copy2(bundled_database_path, database_path)
conn = sqlite3.connect(database_path, check_same_thread=False, timeout=5)
conn.execute('PRAGMA foreign_keys=ON')
conn.execute('PRAGMA busy_timeout=5000')



def dict_factory(cursor, row):
    """This is a function use to format the json when retirve from the  mysql database"""
    d = {}
    for idx, col in enumerate(cursor.description):
        d[col[0]] = row[idx]
    return d


conn.row_factory = dict_factory

# The downloaded legacy database is opt-in, read-only, and never bundled on Vercel.
# Set LEGACY_DATABASE_PATH explicitly to enable retrieval from it; auth is then required.
legacy_database_path = os.environ.get('LEGACY_DATABASE_PATH')
legacy_conn = None
if legacy_database_path and os.path.isfile(legacy_database_path) and os.path.abspath(legacy_database_path) != os.path.abspath(database_path):
    legacy_uri = Path(legacy_database_path).resolve().as_uri() + '?mode=ro'
    legacy_conn = sqlite3.connect(legacy_uri, uri=True, check_same_thread=False, timeout=5)
    legacy_conn.execute('PRAGMA query_only=ON')
    legacy_conn.row_factory = dict_factory

conn.execute('''CREATE TABLE if not exists patient
(pat_id INTEGER PRIMARY KEY AUTOINCREMENT,
pat_first_name TEXT NOT NULL,
pat_last_name TEXT NOT NULL,
pat_insurance_no TEXT NOT NULL,
pat_ph_no TEXT NOT NULL,
pat_date DATE DEFAULT (datetime('now','localtime')),
pat_address TEXT NOT NULL);''')

conn.execute('''CREATE TABLE if not exists doctor
(doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
doc_first_name TEXT NOT NULL,
doc_last_name TEXT NOT NULL,
doc_ph_no TEXT NOT NULL,
doc_date DATE DEFAULT (datetime('now','localtime')),
doc_address TEXT NOT NULL);''')

conn.execute('''CREATE TABLE if not exists nurse
(nur_id INTEGER PRIMARY KEY AUTOINCREMENT,
nur_first_name TEXT NOT NULL,
nur_last_name TEXT NOT NULL,
nur_ph_no TEXT NOT NULL,
nur_date DATE DEFAULT (datetime('now','localtime')),
nur_address TEXT NOT NULL);''')

conn.execute('''CREATE TABLE if not exists appointment
(app_id INTEGER PRIMARY KEY AUTOINCREMENT,
pat_id INTEGER NOT NULL,
doc_id INTEGER NOT NULL,
appointment_date DATE NOT NULL,
FOREIGN KEY(pat_id) REFERENCES patient(pat_id),
FOREIGN KEY(doc_id) REFERENCES doctor(doc_id));''')

conn.execute('''CREATE TABLE if not exists room
(room_no INTEGER PRIMARY KEY,
room_type TEXT NOT NULL,
available INTEGER NOT NULL);''')

conn.execute('''CREATE TABLE if not exists medication
(code INTEGER PRIMARY KEY,
name TEXT NOT NULL,
brand TEXT NOT NULL,
description TEXT);''')

conn.execute('''CREATE TABLE if not exists department
(department_id INTEGER PRIMARY KEY,
name TEXT NOT NULL,
head_id INTEGER NOT NULL,
FOREIGN KEY(head_id) REFERENCES doctor(doc_id));''')

conn.execute('''CREATE TABLE if not exists procedure
(code integer PRIMARY KEY,
name TEXT NOT NULL,
cost INTEGER NOT NULL);''')

conn.execute('''CREATE TABLE if not exists undergoes
(pat_id INTEGER NOT NULL,
proc_code INTEGER NOT NULL,
u_date DATE NOT NULL,
doc_id INTEGER,
nur_id INTEGER,
room_no INTEGER,
PRIMARY KEY(pat_id, proc_code, u_date),
FOREIGN KEY(pat_id) REFERENCES patient(pat_id),
FOREIGN KEY(proc_code) REFERENCES procedure(code),
FOREIGN KEY(doc_id) REFERENCES doctor(doc_id),
FOREIGN KEY(nur_id) REFERENCES nurse(nur_id),
FOREIGN KEY(room_no) REFERENCES room(room_no));''')

conn.execute('''CREATE TABLE if not exists prescribes
(doc_id INTEGER,
pat_id INTEGER,
code INTEGER,
p_date DATE NOT NULL,
app_id INTEGER NOT NULL,
dose INTEGER NOT NULL,
PRIMARY KEY(doc_id, pat_id, code, p_date),
FOREIGN KEY(doc_id) REFERENCES doctor(doc_id),
FOREIGN KEY(pat_id) REFERENCES patient(pat_id),
FOREIGN KEY(code) REFERENCES medication(code),
FOREIGN KEY(app_id) REFERENCES appointment(app_id));''')

# Older local copies called the medication foreign key `med_code`. The ER
# diagram names it `code`; rename it in-place so old demo files migrate safely.
prescribes_columns = {row['name'] for row in conn.execute('PRAGMA table_info(prescribes)').fetchall()}
if 'med_code' in prescribes_columns and 'code' not in prescribes_columns:
    conn.execute('ALTER TABLE prescribes RENAME COLUMN med_code TO code')

conn.executescript('''
CREATE INDEX IF NOT EXISTS idx_appointment_date ON appointment(appointment_date);
CREATE INDEX IF NOT EXISTS idx_appointment_patient ON appointment(pat_id);
CREATE INDEX IF NOT EXISTS idx_appointment_doctor ON appointment(doc_id);
CREATE INDEX IF NOT EXISTS idx_undergoes_patient ON undergoes(pat_id);
CREATE INDEX IF NOT EXISTS idx_prescribes_patient ON prescribes(pat_id);
CREATE INDEX IF NOT EXISTS idx_prescribes_date ON prescribes(p_date);
CREATE INDEX IF NOT EXISTS idx_prescribes_medication ON prescribes(code);
''')
conn.commit()

