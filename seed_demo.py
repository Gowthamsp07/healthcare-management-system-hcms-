"""Create or refresh realistic-looking fictional GM Care demo records."""

import argparse
from datetime import date, timedelta

from package.model import conn

FIRST_NAMES = (
    'Adam', 'Eve', 'Ava', 'Noah', 'Maya', 'Liam', 'Zara', 'Ethan', 'Nina', 'Leo',
    'Amara', 'Owen', 'Mila', 'Arjun', 'Iris', 'Theo', 'Sofia', 'Ravi', 'Lena', 'Kai',
    'Elena', 'Miles', 'Aisha', 'Jonah', 'Ruby', 'Ezra', 'Clara', 'Milo', 'Priya', 'Caleb',
    'Talia', 'Hugo', 'Naomi', 'Felix', 'Anika', 'Eli', 'Leila', 'Oscar', 'June', 'Aiden',
)
LAST_NAMES = (
    'Eve', 'Patel', 'Rivera', 'Chen', 'Brooks', 'Reed', 'Kim', 'Bennett', 'Singh', 'Carter',
    'Diaz', 'Foster', 'Nguyen', 'Price', 'Shah', 'Turner', 'Wright', 'Ali', 'Morris', 'Bell',
    'James', 'Cruz', 'Ward', 'Flores', 'Young', 'Scott', 'Green', 'Baker', 'Adams', 'Murphy',
    'Perry', 'Cooper', 'Bailey', 'Howard', 'Ross', 'Cook', 'Gray', 'Evans', 'Hill', 'Wood',
)
DOCTORS = (
    ('Olivia', 'Hart'), ('Marcus', 'Reed'), ('Priya', 'Nair'), ('Daniel', 'Kim'),
    ('Sofia', 'Bennett'), ('Ethan', 'Brooks'), ('Maya', 'Patel'), ('Noah', 'Rivera'),
    ('Aisha', 'Carter'), ('Leo', 'Nguyen'), ('Nina', 'Foster'), ('Arjun', 'Shah'),
    ('Elena', 'Wright'), ('Miles', 'Chen'), ('Zara', 'Morris'), ('Owen', 'Diaz'),
    ('Clara', 'Singh'), ('Theo', 'Morgan'),
)
NURSES = (
    ('Amara', 'Lee'), ('Caleb', 'Turner'), ('Iris', 'Young'), ('Ravi', 'Flores'),
    ('Lena', 'Ward'), ('Ezra', 'Cooper'), ('Naomi', 'Bell'), ('Milo', 'Price'),
    ('Anika', 'Cruz'), ('Felix', 'Adams'), ('June', 'Gray'), ('Aiden', 'Ross'),
    ('Ruby', 'Howard'), ('Jonah', 'Bailey'), ('Talia', 'Cook'), ('Hugo', 'Evans'),
    ('Ava', 'Perry'), ('Liam', 'Wood'), ('Eve', 'Hill'), ('Adam', 'Murphy'),
    ('Mila', 'Scott'), ('Oscar', 'James'), ('Leila', 'Baker'), ('Nina', 'Green'),
)
DEPARTMENTS = ('Cardiology', 'Family Care', 'Neurology', 'Orthopedics', 'Pediatrics', 'Radiology', 'Wellness', 'Urgent Care')
MEDICINES = (
    ('Cetirizine', 'Northstar Health', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Amoxicillin', 'Harborlight Labs', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Loratadine', 'Cedarline Health', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Ibuprofen', 'Northstar Health', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Metformin', 'Harborlight Labs', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Omeprazole', 'Cedarline Health', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Lisinopril', 'Northstar Health', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Atorvastatin', 'Harborlight Labs', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Amlodipine', 'Cedarline Health', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Losartan', 'Northstar Health', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Acetaminophen', 'Harborlight Labs', 'Fictional sample catalog item; not a treatment recommendation.'),
    ('Vitamin D', 'Cedarline Health', 'Fictional sample catalog item; not a treatment recommendation.'),
)
PROCEDURES = (
    'Wellness consultation', 'Mobility assessment', 'Follow-up review', 'Intake consultation',
    'Care coordination visit', 'Routine screening', 'Referral review', 'Recovery check-in',
    'Imaging consultation', 'Family care visit', 'Neurology consultation', 'Cardiology review',
)


def _refresh_existing_demo():
    """Replace numbered labels only on rows marked as seeded demo data."""
    with conn:
        patients = conn.execute("SELECT pat_id FROM patient WHERE pat_insurance_no LIKE 'SAMPLE-P-%' OR pat_insurance_no LIKE 'DEMO-P-%' ORDER BY pat_id").fetchall()
        for index, row in enumerate(patients):
            first = FIRST_NAMES[index % len(FIRST_NAMES)]
            last = LAST_NAMES[(index * 17 + index // len(FIRST_NAMES) * 3) % len(LAST_NAMES)]
            conn.execute('UPDATE patient SET pat_first_name=?,pat_last_name=?,pat_address=? WHERE pat_id=?',
                         (first, last, f'{10 + index % 80} Meadow Lane, Sample District', row['pat_id']))

        doctors = conn.execute("SELECT doc_id FROM doctor WHERE doc_address IN ('GM Care Sample Clinic','AetherCare Sample Clinic') ORDER BY doc_id").fetchall()
        for index, row in enumerate(doctors):
            first, last = DOCTORS[index % len(DOCTORS)]
            conn.execute('UPDATE doctor SET doc_first_name=?,doc_last_name=?,doc_address=? WHERE doc_id=?',
                         (first, last, 'GM Care Sample Clinic', row['doc_id']))

        nurses = conn.execute("SELECT nur_id FROM nurse WHERE nur_address IN ('GM Care Sample Clinic','AetherCare Sample Clinic') ORDER BY nur_id").fetchall()
        for index, row in enumerate(nurses):
            first, last = NURSES[index % len(NURSES)]
            conn.execute('UPDATE nurse SET nur_first_name=?,nur_last_name=?,nur_address=? WHERE nur_id=?',
                         (first, last, 'GM Care Sample Clinic', row['nur_id']))

        for index, (name, brand, description) in enumerate(MEDICINES, 1):
            conn.execute('UPDATE medication SET name=?,brand=?,description=? WHERE code=?',
                         (name, brand, description, 7000 + index))
        for index, name in enumerate(PROCEDURES, 1):
            conn.execute('UPDATE "procedure" SET name=? WHERE code=?', (name, 8000 + index))

        today = date.today()
        for index, row in enumerate(conn.execute('SELECT app_id FROM appointment WHERE app_id BETWEEN 1 AND 150 ORDER BY app_id').fetchall(), 1):
            offset = (index * 7 % 91) - 60
            conn.execute('UPDATE appointment SET appointment_date=? WHERE app_id=?',
                         ((today + timedelta(days=offset)).isoformat(), row['app_id']))
        for index, row in enumerate(conn.execute('SELECT rowid FROM prescribes WHERE rowid BETWEEN 1 AND 120 ORDER BY rowid').fetchall(), 1):
            conn.execute('UPDATE prescribes SET p_date=? WHERE rowid=?', ((today - timedelta(days=index % 45)).isoformat(), row['rowid']))
        for index, row in enumerate(conn.execute('SELECT rowid FROM undergoes WHERE rowid BETWEEN 1 AND 80 ORDER BY rowid').fetchall(), 1):
            conn.execute('UPDATE undergoes SET u_date=? WHERE rowid=?', ((today - timedelta(days=index % 75)).isoformat(), row['rowid']))

    print(f'Refreshed names, catalog labels, and sample dates for {len(patients)} fictional patients, {len(doctors)} doctors, and {len(nurses)} clinicians.')


def _seed_empty_demo():
    with conn:
        for index in range(120):
            first = FIRST_NAMES[index % len(FIRST_NAMES)]
            last = LAST_NAMES[(index * 17 + index // len(FIRST_NAMES) * 3) % len(LAST_NAMES)]
            conn.execute(
                'INSERT INTO patient(pat_first_name,pat_last_name,pat_insurance_no,pat_ph_no,pat_address) VALUES(?,?,?,?,?)',
                (first, last, f'DEMO-P-{index + 1:04d}', f'555-01{index % 100:02d}', f'{10 + index % 80} Meadow Lane, Sample District'),
            )

        for index, (first, last) in enumerate(DOCTORS, 1):
            conn.execute('INSERT INTO doctor(doc_first_name,doc_last_name,doc_ph_no,doc_address) VALUES(?,?,?,?)',
                         (first, last, f'555-02{index:02d}', 'GM Care Sample Clinic'))

        for index, (first, last) in enumerate(NURSES, 1):
            conn.execute('INSERT INTO nurse(nur_first_name,nur_last_name,nur_ph_no,nur_address) VALUES(?,?,?,?)',
                         (first, last, f'555-03{index:02d}', 'GM Care Sample Clinic'))

        for index, name in enumerate(DEPARTMENTS, 1):
            conn.execute('INSERT INTO department(department_id,name,head_id) VALUES(?,?,?)', (index, name, (index - 1) % len(DOCTORS) + 1))
        for index, medicine in enumerate(MEDICINES, 1):
            conn.execute('INSERT INTO medication(code,name,brand,description) VALUES(?,?,?,?)', (7000 + index, *medicine))
        for index, name in enumerate(PROCEDURES, 1):
            conn.execute('INSERT INTO "procedure"(code,name,cost) VALUES(?,?,?)', (8000 + index, name, 50 + index * 15))
        for index in range(1, 25):
            conn.execute('INSERT INTO room(room_no,room_type,available) VALUES(?,?,?)',
                         (100 + index, ('Consultation', 'Observation', 'Wellness')[index % 3], int(index % 4 != 0)))

        today = date.today()
        appointment_ids = []
        for index in range(1, 151):
            offset = (index * 7 % 91) - 60
            cursor = conn.execute('INSERT INTO appointment(pat_id,doc_id,appointment_date) VALUES(?,?,?)',
                                  ((index - 1) % 120 + 1, (index * 5 - 1) % len(DOCTORS) + 1, (today + timedelta(days=offset)).isoformat()))
            appointment_ids.append(cursor.lastrowid)
        for index in range(1, 121):
            conn.execute('INSERT INTO prescribes(doc_id,pat_id,med_code,p_date,app_id,dose) VALUES(?,?,?,?,?,?)',
                         ((index * 5 - 1) % len(DOCTORS) + 1, index, 7000 + (index - 1) % len(MEDICINES) + 1,
                          (today - timedelta(days=index % 45)).isoformat(), appointment_ids[index - 1], 1 + index % 3))
        for index in range(1, 81):
            conn.execute('INSERT INTO undergoes(pat_id,proc_code,u_date,doc_id,nur_id,room_no) VALUES(?,?,?,?,?,?)',
                         (index, 8000 + (index - 1) % len(PROCEDURES) + 1,
                          (today - timedelta(days=index % 75)).isoformat(), (index - 1) % len(DOCTORS) + 1,
                          (index - 1) % len(NURSES) + 1, 101 + (index - 1) % 24))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--refresh', action='store_true', help='replace numbered demo labels with realistic fictional names')
    args = parser.parse_args()
    if args.refresh:
        _refresh_existing_demo()
    elif conn.execute('SELECT COUNT(*) AS n FROM patient').fetchone()['n']:
        print('Database already has patient rows; left existing records unchanged. Run with --refresh to update only marked demo rows.')
        return
    else:
        _seed_empty_demo()

    counts = {table: conn.execute(f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()['n'] for table in (
        'patient', 'doctor', 'nurse', 'appointment', 'room', 'medication', 'department', 'procedure', 'prescribes', 'undergoes')}
    print(f"GM Care demo database: {sum(counts.values())} fictional records across {len(counts)} tables: {counts}")


if __name__ == '__main__':
    main()
