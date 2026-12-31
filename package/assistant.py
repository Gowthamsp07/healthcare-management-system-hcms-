"""Hybrid retrieval assistant over the live, structured SQLite records.

Local mode uses BM25. If an operator explicitly configures a compatible model
API and approves record transmission, embeddings rerank BM25 candidates and a
chat model drafts grounded answers or operation proposals.
"""

import json
import math
import os
import re
import urllib.error
import urllib.request
from collections import Counter
from datetime import date, timedelta

from package.model import conn, legacy_conn

TABLES = (
    ('patients', 'patient'), ('doctors', 'doctor'), ('nurses', 'nurse'),
    ('appointments', 'appointment'), ('rooms', 'room'), ('medications', 'medication'),
    ('departments', 'department'), ('procedures', 'procedure'),
    ('prescriptions', 'prescribes'), ('care journeys', 'undergoes'),
)
STOP = set('a about across all and are can current do does explain give how i in is it me of on our please show tell the there this to today what which who with'.split())
SYNONYMS = {
    'booking': 'appointment schedule visit', 'bookings': 'appointment schedule visit',
    'visits': 'appointment schedule', 'clinician': 'doctor nurse provider', 'clinicians': 'doctor nurse provider',
    'staff': 'doctor nurse', 'meds': 'medication drug', 'drug': 'medication', 'drugs': 'medication',
    'space': 'room', 'spaces': 'room', 'capacity': 'room available', 'treatment': 'prescription procedure',
    'treatments': 'prescription procedure', 'workload': 'appointment schedule', 'assigned': 'assignment',
}


def _tokens(text):
    return [token for token in re.findall(r'[a-z0-9]+', text.casefold()) if len(token) > 1 and token not in STOP]


def _counts():
    result = {}
    for label, table in TABLES:
        result[label] = conn.execute(f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()['n']
        if legacy_conn:
            result[label] += legacy_conn.execute(f'SELECT COUNT(*) AS n FROM "{table}"').fetchone()['n']
    return result


def _documents():
    queries = [
        ('patients', "SELECT 'patient ' || pat_id AS id, pat_first_name || ' ' || pat_last_name AS label, 'registered ' || pat_date || ', insurance ' || pat_insurance_no || ', phone ' || pat_ph_no || ', address ' || pat_address AS detail FROM patient ORDER BY pat_id DESC LIMIT 2000"),
        ('doctors', "SELECT 'doctor ' || doc_id AS id, doc_first_name || ' ' || doc_last_name AS label, 'phone ' || doc_ph_no || ', office ' || doc_address || ', registered ' || doc_date AS detail FROM doctor ORDER BY doc_id DESC LIMIT 500"),
        ('nurses', "SELECT 'nurse ' || nur_id AS id, nur_first_name || ' ' || nur_last_name AS label, 'phone ' || nur_ph_no || ', office ' || nur_address || ', registered ' || nur_date AS detail FROM nurse ORDER BY nur_id DESC LIMIT 500"),
        ('appointments', "SELECT 'appointment ' || a.app_id AS id, 'patient ' || a.pat_id || ' ' || p.pat_first_name || ' ' || p.pat_last_name || ' with doctor ' || a.doc_id || ' ' || d.doc_first_name || ' ' || d.doc_last_name AS label, 'scheduled ' || a.appointment_date AS detail FROM appointment a JOIN patient p ON p.pat_id=a.pat_id JOIN doctor d ON d.doc_id=a.doc_id ORDER BY a.appointment_date DESC LIMIT 2000"),
        ('rooms', "SELECT room_no AS id, room_type AS label, CASE WHEN available=1 THEN 'available' ELSE 'occupied' END AS detail FROM room ORDER BY room_no LIMIT 500"),
        ('medications', "SELECT code AS id, name || ' · ' || brand AS label, COALESCE(description,'') AS detail FROM medication ORDER BY code LIMIT 500"),
        ('departments', "SELECT 'department ' || dep.department_id AS id, dep.name AS label, 'lead doctor ' || dep.head_id || ' ' || d.doc_first_name || ' ' || d.doc_last_name AS detail FROM department dep LEFT JOIN doctor d ON d.doc_id=dep.head_id ORDER BY dep.department_id LIMIT 500"),
        ('procedures', "SELECT code AS id, name AS label, 'cost ' || cost AS detail FROM procedure ORDER BY code LIMIT 500"),
        ('prescriptions', "SELECT 'prescription ' || pr.rowid AS id, 'patient ' || pr.pat_id || ' ' || p.pat_first_name || ' ' || p.pat_last_name || ' medication ' || m.name AS label, 'doctor ' || pr.doc_id || ', brand ' || m.brand || ', dose ' || pr.dose || ', date ' || pr.p_date || ', appointment ' || pr.app_id AS detail FROM prescribes pr JOIN patient p ON p.pat_id=pr.pat_id JOIN medication m ON m.code=pr.code ORDER BY pr.p_date DESC LIMIT 2000"),
        ('care journeys', "SELECT 'care record ' || u.rowid AS id, 'patient ' || u.pat_id || ' ' || p.pat_first_name || ' ' || p.pat_last_name || ' procedure ' || pr.name AS label, 'doctor ' || u.doc_id || ' ' || d.doc_first_name || ' ' || d.doc_last_name || ', nurse ' || u.nur_id || ' ' || n.nur_first_name || ' ' || n.nur_last_name || ', room ' || u.room_no || ', date ' || u.u_date AS detail FROM undergoes u JOIN patient p ON p.pat_id=u.pat_id JOIN procedure pr ON pr.code=u.proc_code JOIN doctor d ON d.doc_id=u.doc_id JOIN nurse n ON n.nur_id=u.nur_id ORDER BY u.u_date DESC LIMIT 2000"),
    ]
    documents = []
    sources = [(conn, '')]
    if legacy_conn:
        sources.append((legacy_conn, 'legacy '))
    for database, prefix in sources:
        source_queries = queries
        for source, sql in source_queries:
            for row in database.execute(sql).fetchall():
                content = (prefix + source + ' ' + ' '.join(str(value or '') for value in row.values()))[:320]
                documents.append({'source': prefix + source, 'text': content})
    return documents


def _bm25(question, documents, limit=80):
    terms = _tokens(question)
    expanded = list(terms)
    for term in terms:
        expanded.extend(_tokens(SYNONYMS.get(term, '')))
    qterms = set(expanded)
    tokenized = [_tokens(doc['text']) for doc in documents]
    total = max(1, len(documents))
    average_length = sum(map(len, tokenized)) / total or 1
    document_frequency = Counter(term for row in tokenized for term in set(row))
    ranked = []
    for index, words in enumerate(tokenized):
        frequencies = Counter(words)
        score = 0.0
        for term in qterms:
            frequency = frequencies.get(term, 0)
            if not frequency:
                continue
            inverse = math.log(1 + (total - document_frequency[term] + 0.5) / (document_frequency[term] + 0.5))
            norm = frequency + 1.5 * (1 - 0.75 + 0.75 * len(words) / average_length)
            score += inverse * (frequency * 2.5 / norm)
        if score:
            ranked.append((score, documents[index]))
    ranked.sort(key=lambda item: (-item[0], item[1]['source'], item[1]['text']))
    return ranked[:limit]


def _provider_enabled():
    return bool(os.getenv('RAG_API_KEY')) and os.getenv('RAG_EXTERNAL_DATA_APPROVED') == '1'


def _provider_post(route, payload):
    base = os.getenv('RAG_API_BASE', 'https://api.openai.com/v1').rstrip('/')
    from urllib.parse import urlsplit
    parsed = urlsplit(base)
    if parsed.scheme != 'https' and parsed.hostname not in ('127.0.0.1', 'localhost'):
        raise ValueError('RAG_API_BASE must use HTTPS unless it points to localhost.')
    body = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(base + route, data=body, headers={
        'Authorization': 'Bearer ' + os.environ['RAG_API_KEY'],
        'Content-Type': 'application/json',
    }, method='POST')
    with urllib.request.urlopen(req, timeout=12) as response:
        return json.loads(response.read().decode('utf-8'))


def _model_operation(question):
    """Use constrained tool calling to turn a plain-language request into a draft."""
    result = _provider_post('/chat/completions', {
        'model': os.getenv('RAG_CHAT_MODEL', 'gpt-4.1-mini'),
        'temperature': 0,
        'messages': [
            {'role': 'system', 'content': 'Only draft an operation when the user explicitly asks to schedule or reschedule an appointment or assign a care procedure. Extract IDs and ISO date exactly. Never invent identifiers. Never draft deletion, prescriptions, diagnosis or treatment decisions.'},
            {'role': 'user', 'content': question},
        ],
        'tools': [{
            'type': 'function',
            'function': {
                'name': 'draft_operation',
                'description': 'Draft a new appointment, a reschedule, or a care assignment. This only drafts a preview; a human must confirm before anything is written.',
                'parameters': {
                    'type': 'object', 'additionalProperties': False,
                    'properties': {
                        'kind': {'type': 'string', 'enum': ['appointment', 'care_assignment', 'reschedule']},
                        'appointment_id': {'type': 'integer'},
                        'patient_id': {'type': 'integer'}, 'doctor_id': {'type': 'integer'},
                        'date': {'type': 'string', 'description': 'Calendar date as YYYY-MM-DD'},
                        'nurse_id': {'type': 'integer'}, 'room_no': {'type': 'integer'}, 'proc_code': {'type': 'integer'},
                    },
                    'required': ['kind', 'date'],
                },
            },
        }],
        'tool_choice': 'auto',
    })
    calls = result.get('choices', [{}])[0].get('message', {}).get('tool_calls', [])
    for call in calls:
        if call.get('function', {}).get('name') == 'draft_operation':
            args = json.loads(call['function']['arguments'])
            return {key: args[key] for key in ('kind', 'appointment_id', 'patient_id', 'doctor_id', 'date', 'nurse_id', 'room_no', 'proc_code') if key in args}
    return None


def _semantic_rerank(question, ranked):
    candidates = ranked[:80]
    if not candidates:
        return []
    model = os.getenv('RAG_EMBEDDING_MODEL', 'text-embedding-3-small')
    result = _provider_post('/embeddings', {'model': model, 'input': [question] + [doc['text'] for _, doc in candidates]})
    vectors = [item['embedding'] for item in sorted(result['data'], key=lambda row: row['index'])]
    query_vector = vectors[0]
    query_norm = math.sqrt(sum(value * value for value in query_vector)) or 1
    max_bm25 = max((score for score, _ in candidates), default=1) or 1
    reranked = []
    for index, (bm25_score, doc) in enumerate(candidates, 1):
        vector = vectors[index]
        norm = math.sqrt(sum(value * value for value in vector)) or 1
        cosine = sum(a * b for a, b in zip(query_vector, vector)) / (query_norm * norm)
        lexical = bm25_score / max_bm25
        reranked.append((0.62 * cosine + 0.38 * lexical, doc))
    return sorted(reranked, key=lambda item: (-item[0], item[1]['source'], item[1]['text']))


def _generated_answer(question, selected):
    context = '\n'.join(f"[{doc['source']}] {doc['text']}" for doc in selected)
    model = os.getenv('RAG_CHAT_MODEL', 'gpt-4.1-mini')
    result = _provider_post('/chat/completions', {
        'model': model,
        'temperature': 0.1,
        'max_tokens': 450,
        'messages': [
            {'role': 'system', 'content': 'Answer only from the retrieved database snippets. Say when the data is insufficient. Summarize operations, never recommend diagnosis, treatment, medication or clinical decisions. Keep names and identifiers only when needed to answer the exact question. Do not invent facts.'},
            {'role': 'user', 'content': f'Question: {question}\n\nRetrieved records:\n{context}'},
        ],
    })
    return result['choices'][0]['message']['content'].strip()


def _overview(counts):
    today = date.today().isoformat()
    upcoming = past = open_rooms = 0
    doctor_load = Counter()
    department_load = Counter()
    for database in (conn, legacy_conn):
        if database is None:
            continue
        upcoming += database.execute('SELECT COUNT(*) AS n FROM appointment WHERE appointment_date >= ?', (today,)).fetchone()['n']
        past += database.execute('SELECT COUNT(*) AS n FROM appointment WHERE appointment_date < ?', (today,)).fetchone()['n']
        open_rooms += database.execute('SELECT COUNT(*) AS n FROM room WHERE available=1').fetchone()['n']
        for row in database.execute('''SELECT d.doc_first_name || ' ' || d.doc_last_name AS name, COUNT(*) AS n
            FROM appointment a JOIN doctor d ON d.doc_id=a.doc_id WHERE a.appointment_date >= ?
            GROUP BY a.doc_id''', (today,)).fetchall():
            doctor_load[row['name']] += row['n']
        for row in database.execute('''SELECT dep.name, COUNT(a.app_id) AS n FROM department dep
            LEFT JOIN doctor d ON d.doc_id=dep.head_id LEFT JOIN appointment a ON a.doc_id=d.doc_id
            AND a.appointment_date >= ? GROUP BY dep.department_id''', (today,)).fetchall():
            department_load[row['name']] += row['n']
    total_rooms = counts['rooms']
    text = (f"Current records: {counts['patients']} patients, {counts['doctors']} doctors, {counts['nurses']} nurses, "
            f"{counts['appointments']} appointments, {counts['departments']} departments, {counts['medications']} medications, "
            f"{counts['procedures']} procedures, {counts['prescriptions']} prescriptions and {counts['care journeys']} care journeys. "
            f"Appointments on or after today: {upcoming}; earlier appointments: {past}. "
            f"Rooms marked available: {open_rooms} of {total_rooms}.")
    busiest = doctor_load.most_common(1)
    if busiest:
        text += f" Most scheduled doctor from today onward: {busiest[0][0]} ({busiest[0][1]} appointments)."
    top_departments = department_load.most_common(3)
    if top_departments:
        text += ' Departments with the most appointments under their lead doctor: ' + ', '.join(f'{name} ({number})' for name, number in top_departments) + '.'
    sources = ['demo ' + table for _, table in TABLES]
    if legacy_conn:
        sources.extend('legacy ' + table for _, table in TABLES)
    return {'answer': text, 'sources': sources}


def _extract_id(text, names):
    for name in names:
        match = re.search(r'\b' + name + r'\s*(?:(?:id|number|no\.?|code)\s*)?#?\s*(\d+)\b', text, re.I)
        if match:
            return int(match.group(1))
    return None


def _parse_requested_date(text):
    iso = re.search(r'\b(20\d{2}-\d{2}-\d{2})\b', text)
    if iso:
        try:
            return date.fromisoformat(iso.group(1)).isoformat()
        except ValueError:
            return None
    lowered = text.casefold()
    today = date.today()
    if re.search(r'\bday after tomorrow\b', lowered):
        return (today + timedelta(days=2)).isoformat()
    if re.search(r'\btoday\b', lowered):
        return today.isoformat()
    if re.search(r'\btomorrow\b', lowered):
        return (today + timedelta(days=1)).isoformat()

    weekdays = {name.casefold(): index for index, name in enumerate(
        ('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'))}
    weekday_match = re.search(r'\b(next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b', lowered)
    if weekday_match:
        target = weekdays[weekday_match.group(2)]
        offset = (target - today.weekday()) % 7
        if offset == 0 or weekday_match.group(1):
            offset = offset or 7
        return (today + timedelta(days=offset)).isoformat()

    month_match = re.search(
        r'\b(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{1,2})(?:,?\s+(20\d{2}))?\b',
        lowered)
    if month_match:
        months = {name.casefold(): index for index, name in enumerate(
            ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'), 1)}
        month = months[month_match.group(1)]
        day = int(month_match.group(2))
        year = int(month_match.group(3)) if month_match.group(3) else today.year
        try:
            candidate = date(year, month, day)
        except ValueError:
            return None
        if not month_match.group(3) and candidate < today:
            try:
                candidate = candidate.replace(year=today.year + 1)
            except ValueError:
                return None
        return candidate.isoformat()
    return None


def _resolve_named_id(question, table, id_column, first_column, last_column, label):
    rows = conn.execute(f'SELECT {id_column} AS id, {first_column} AS first_name, {last_column} AS last_name FROM "{table}"').fetchall()
    matches = []
    for row in rows:
        full_name = f"{row['first_name']} {row['last_name']}"
        if re.search(r'(?<![a-z])' + re.escape(full_name.casefold()) + r'(?![a-z])', question.casefold()):
            matches.append((len(full_name), row['id'], full_name))
    if not matches:
        return None, None
    longest = max(item[0] for item in matches)
    matches = [item for item in matches if item[0] == longest]
    ids = {item[1] for item in matches}
    if len(ids) != 1:
        names = ', '.join(sorted({item[2] for item in matches}))
        return None, f"I found more than one matching {label}: {names}. Please include the record ID."
    return matches[0][1], None


def _resolve_catalog_id(question, table, id_column, name_column, label):
    rows = conn.execute(f'SELECT {id_column} AS id, {name_column} AS name FROM "{table}"').fetchall()
    matches = [row for row in rows if re.search(r'(?<![a-z])' + re.escape(str(row['name']).casefold()) + r'(?![a-z])', question.casefold())]
    if not matches:
        return None, None
    longest = max(len(row['name']) for row in matches)
    matches = [row for row in matches if len(row['name']) == longest]
    if len({row['id'] for row in matches}) > 1:
        return None, f"I found multiple matching {label} records. Please include its ID or code."
    return matches[0]['id'], None


def _parse_operation(question):
    lowered = question.casefold()
    if not re.search(r'\b(assign|schedule|book|reserve|arrange|create|make|reschedule|move|need|want)\b|set\s+up|\b(slot|appointment)\b.*\b(for|with)\b', lowered):
        return None
    requested_date = _parse_requested_date(question)
    if 'reschedule' in lowered or 'move appointment' in lowered:
        appointment_id = _extract_id(question, ('appointment', 'visit'))
        if not requested_date:
            return {'error': 'What new date should I use? Try “tomorrow”, “next Tuesday”, or a date such as 2027-05-03.'}
        if not appointment_id:
            patient_id, error = _resolve_named_id(question, 'patient', 'pat_id', 'pat_first_name', 'pat_last_name', 'patient')
            if error:
                return {'error': error}
            doctor_id, error = _resolve_named_id(question, 'doctor', 'doc_id', 'doc_first_name', 'doc_last_name', 'doctor')
            if error:
                return {'error': error}
            if patient_id and doctor_id:
                matches = conn.execute('SELECT app_id FROM appointment WHERE pat_id=? AND doc_id=? ORDER BY appointment_date DESC LIMIT 2',
                                       (patient_id, doctor_id)).fetchall()
                if len(matches) == 1:
                    appointment_id = matches[0]['app_id']
                elif len(matches) > 1:
                    return {'error': 'I found multiple visits for that patient and doctor. Please include the appointment ID.'}
        if not appointment_id:
            return {'error': 'To reschedule, include the appointment ID, or the patient and doctor names when they identify one appointment.'}
        return {'kind': 'reschedule', 'appointment_id': appointment_id, 'date': requested_date}

    patient_id = _extract_id(question, ('patient',))
    doctor_id = _extract_id(question, ('doctor', 'physician', 'dr'))
    error = None
    if not patient_id:
        patient_id, error = _resolve_named_id(question, 'patient', 'pat_id', 'pat_first_name', 'pat_last_name', 'patient')
    if error:
        return {'error': error}
    if not doctor_id:
        doctor_id, error = _resolve_named_id(question, 'doctor', 'doc_id', 'doc_first_name', 'doc_last_name', 'doctor')
    if error:
        return {'error': error}
    if not requested_date:
        return {'error': 'What date should I use? Try “tomorrow”, “next Tuesday”, or a date such as 2027-05-03.'}
    if not patient_id or not doctor_id:
        return {'error': 'I need one patient and one doctor. Use their full names (for example, “Adam Morgan with Olivia Hart”) or record IDs.'}
    care_words = any(word in lowered for word in ('care assignment', 'assign care', 'procedure', 'nurse', 'room'))
    if care_words:
        nurse_id = _extract_id(question, ('nurse',))
        room_no = _extract_id(question, ('room',))
        proc_code = _extract_id(question, ('procedure', 'proc'))
        if not nurse_id:
            nurse_id, error = _resolve_named_id(question, 'nurse', 'nur_id', 'nur_first_name', 'nur_last_name', 'nurse')
        if error:
            return {'error': error}
        if not proc_code:
            proc_code, error = _resolve_catalog_id(question, 'procedure', 'code', 'name', 'procedure')
        if error:
            return {'error': error}
        if not all((nurse_id, room_no, proc_code)):
            return {'error': 'To draft a care assignment, include a nurse name or ID, room number, and procedure name or code.'}
        return {'kind': 'care_assignment', 'patient_id': patient_id, 'doctor_id': doctor_id,
                'nurse_id': nurse_id, 'room_no': room_no, 'proc_code': proc_code, 'date': requested_date}
    return {'kind': 'appointment', 'patient_id': patient_id, 'doctor_id': doctor_id, 'date': requested_date}


def _valid_operation(operation):
    if not operation or operation.get('error'):
        return operation
    if operation.get('kind') not in ('appointment', 'care_assignment', 'reschedule'):
        return {'error': 'That operation is not supported.'}
    try:
        if operation['kind'] == 'reschedule':
            operation['appointment_id'] = int(operation['appointment_id'])
            date.fromisoformat(operation['date'])
            current = conn.execute('SELECT pat_id,doc_id FROM appointment WHERE app_id=?', (operation['appointment_id'],)).fetchone()
            if not current:
                return {'error': f"Appointment {operation['appointment_id']} was not found."}
            conflict = conn.execute('SELECT 1 FROM appointment WHERE pat_id=? AND doc_id=? AND appointment_date=? AND app_id<>?',
                                    (current['pat_id'], current['doc_id'], operation['date'], operation['appointment_id'])).fetchone()
            if conflict:
                return {'error': 'That patient already has an appointment with this doctor on the requested date.'}
            return operation
        for key in ('patient_id', 'doctor_id'):
            operation[key] = int(operation[key])
        if operation['kind'] == 'care_assignment':
            for key in ('nurse_id', 'room_no', 'proc_code'):
                operation[key] = int(operation[key])
    except (KeyError, TypeError, ValueError):
        return {'error': 'The assignment draft is missing a valid record ID.'}
    try:
        date.fromisoformat(operation['date'])
    except (ValueError, TypeError):
        return {'error': 'Use a valid calendar date in YYYY-MM-DD format.'}
    if not conn.execute('SELECT 1 FROM patient WHERE pat_id=?', (operation['patient_id'],)).fetchone():
        return {'error': f"Patient {operation['patient_id']} was not found."}
    if not conn.execute('SELECT 1 FROM doctor WHERE doc_id=?', (operation['doctor_id'],)).fetchone():
        return {'error': f"Doctor {operation['doctor_id']} was not found."}
    if operation['kind'] == 'care_assignment':
        if not conn.execute('SELECT 1 FROM nurse WHERE nur_id=?', (operation['nurse_id'],)).fetchone():
            return {'error': f"Nurse {operation['nurse_id']} was not found."}
        if not conn.execute('SELECT 1 FROM procedure WHERE code=?', (operation['proc_code'],)).fetchone():
            return {'error': f"Procedure {operation['proc_code']} was not found."}
        room = conn.execute('SELECT available FROM room WHERE room_no=?', (operation['room_no'],)).fetchone()
        if not room or not room['available']:
            return {'error': f"Room {operation['room_no']} is missing or not marked available."}
        conflict = conn.execute('SELECT 1 FROM undergoes WHERE room_no=? AND u_date=?', (operation['room_no'], operation['date'])).fetchone()
        if conflict:
            return {'error': 'That room already has a care assignment on this date.'}
    else:
        conflict = conn.execute('SELECT 1 FROM appointment WHERE pat_id=? AND doc_id=? AND appointment_date=?',
                                (operation['patient_id'], operation['doctor_id'], operation['date'])).fetchone()
        if conflict:
            return {'error': 'That patient already has an appointment with this doctor on that date.'}
    return operation


def _draft_summary(operation):
    if operation['kind'] == 'reschedule':
        row = conn.execute('''SELECT p.pat_first_name,p.pat_last_name,d.doc_first_name,d.doc_last_name,a.appointment_date
            FROM appointment a JOIN patient p ON p.pat_id=a.pat_id JOIN doctor d ON d.doc_id=a.doc_id
            WHERE a.app_id=?''', (operation['appointment_id'],)).fetchone()
        return (f"Move appointment {operation['appointment_id']} for {row['pat_first_name']} {row['pat_last_name']} "
                f"with {row['doc_first_name']} {row['doc_last_name']} from {row['appointment_date']} to {operation['date']}?")
    patient = conn.execute('SELECT pat_first_name,pat_last_name FROM patient WHERE pat_id=?', (operation['patient_id'],)).fetchone()
    doctor = conn.execute('SELECT doc_first_name,doc_last_name FROM doctor WHERE doc_id=?', (operation['doctor_id'],)).fetchone()
    p_name = f"{patient['pat_first_name']} {patient['pat_last_name']}"
    d_name = f"{doctor['doc_first_name']} {doctor['doc_last_name']}"
    if operation['kind'] == 'appointment':
        return f"Schedule an appointment for {p_name} with {d_name} on {operation['date']}?"
    nurse = conn.execute('SELECT nur_first_name,nur_last_name FROM nurse WHERE nur_id=?', (operation['nurse_id'],)).fetchone()
    procedure = conn.execute('SELECT name FROM procedure WHERE code=?', (operation['proc_code'],)).fetchone()
    return (f"Assign {p_name} to {procedure['name']} on {operation['date']}, with {d_name}, "
            f"{nurse['nur_first_name']} {nurse['nur_last_name']} and room {operation['room_no']}?")


def _record_context(question, context=None):
    """Answer common record questions directly from SQLite and retain a safe follow-up handle."""
    lowered = question.casefold()
    kinds = {
        'patient': ('patient', 'patients', 'people'),
        'doctor': ('doctor', 'doctors', 'physician', 'provider'),
        'nurse': ('nurse', 'nurses'),
    }
    resolved = None
    for kind, words in kinds.items():
        resolved_id, error = _resolve_named_id(question,
            {'patient': 'patient', 'doctor': 'doctor', 'nurse': 'nurse'}[kind],
            {'patient': 'pat_id', 'doctor': 'doc_id', 'nurse': 'nur_id'}[kind],
            {'patient': 'pat_first_name', 'doctor': 'doc_first_name', 'nurse': 'nur_first_name'}[kind],
            {'patient': 'pat_last_name', 'doctor': 'doc_last_name', 'nurse': 'nur_last_name'}[kind], kind)
        if error:
            return {'answer': error, 'sources': [], 'mode': 'live-sql-lookup', 'proposal': None}
        if resolved_id:
            resolved = (kind, resolved_id)
            break
    if not resolved and isinstance(context, dict) and context.get('type') in kinds:
        try:
            resolved = (context['type'], int(context['id']))
        except (KeyError, TypeError, ValueError):
            resolved = None
    if resolved:
        kind, record_id = resolved
        tables = {
            'patient': ('patient', 'pat_id', 'pat_first_name', 'pat_last_name', 'pat_ph_no', 'pat_address', 'pat_insurance_no', 'pat_date'),
            'doctor': ('doctor', 'doc_id', 'doc_first_name', 'doc_last_name', 'doc_ph_no', 'doc_address', None, 'doc_date'),
            'nurse': ('nurse', 'nur_id', 'nur_first_name', 'nur_last_name', 'nur_ph_no', 'nur_address', None, 'nur_date'),
        }
        table, id_col, first, last, phone, address, insurance, registered = tables[kind]
        row = conn.execute(f'SELECT * FROM "{table}" WHERE {id_col}=?', (record_id,)).fetchone()
        if not row:
            return {'answer': f'The {kind} record {record_id} was not found in the demo database.', 'sources': [table], 'mode': 'live-sql-lookup', 'proposal': None}
        name = f"{row[first]} {row[last]}"
        new_context = {'type': kind, 'id': record_id, 'name': name}
        fields = []
        if any(term in lowered for term in ('phone', 'call', 'contact')): fields.append(f"phone {row[phone]}")
        if any(term in lowered for term in ('address', 'where', 'location')): fields.append(f"address {row[address]}")
        if insurance and any(term in lowered for term in ('insurance', 'policy')): fields.append(f"insurance number {row[insurance]}")
        if any(term in lowered for term in ('registered', 'registration', 'joined')): fields.append(f"registered {row[registered]}")
        if kind == 'patient' and any(term in lowered for term in ('appointment', 'booking', 'visit', 'schedule')):
            appointments = conn.execute('''SELECT a.app_id,a.appointment_date,d.doc_first_name,d.doc_last_name FROM appointment a
                JOIN doctor d ON d.doc_id=a.doc_id WHERE a.pat_id=? ORDER BY a.appointment_date DESC LIMIT 10''', (record_id,)).fetchall()
            fields.append('appointments: ' + ('; '.join(f"#{a['app_id']} on {a['appointment_date']} with {a['doc_first_name']} {a['doc_last_name']}" for a in appointments) if appointments else 'none recorded'))
        if kind == 'patient' and any(term in lowered for term in ('doctor', 'physician', 'provider', 'nurse', 'clinician')):
            care_team = conn.execute('''SELECT d.doc_first_name || ' ' || d.doc_last_name AS doctor,
                n.nur_first_name || ' ' || n.nur_last_name AS nurse, u.u_date FROM undergoes u
                JOIN doctor d ON d.doc_id=u.doc_id JOIN nurse n ON n.nur_id=u.nur_id
                WHERE u.pat_id=? ORDER BY u.u_date DESC LIMIT 10''', (record_id,)).fetchall()
            appointments = conn.execute('''SELECT DISTINCT d.doc_first_name || ' ' || d.doc_last_name AS doctor
                FROM appointment a JOIN doctor d ON d.doc_id=a.doc_id WHERE a.pat_id=? ORDER BY doctor''', (record_id,)).fetchall()
            names = sorted({row['doctor'] for row in appointments} | {row['doctor'] for row in care_team})
            nurses = sorted({row['nurse'] for row in care_team})
            fields.append('doctors in recorded appointments or care: ' + (', '.join(names) if names else 'none recorded'))
            if 'nurse' in lowered or 'clinician' in lowered:
                fields.append('nurses in recorded care: ' + (', '.join(nurses) if nurses else 'none recorded'))
        if kind == 'patient' and any(term in lowered for term in ('prescription', 'medication', 'medicine', 'drug')):
            meds = conn.execute('''SELECT m.name,m.brand,pr.dose,pr.p_date,d.doc_first_name,d.doc_last_name FROM prescribes pr
                JOIN medication m ON m.code=pr.code JOIN doctor d ON d.doc_id=pr.doc_id WHERE pr.pat_id=? ORDER BY pr.p_date DESC LIMIT 10''', (record_id,)).fetchall()
            fields.append('prescription records: ' + ('; '.join(f"{m['name']} ({m['brand']}), {m['dose']}, recorded {m['p_date']} by {m['doc_first_name']} {m['doc_last_name']}" for m in meds) if meds else 'none recorded'))
        if kind == 'patient' and any(term in lowered for term in ('procedure', 'care', 'journey', 'undergoes')):
            journeys = conn.execute('''SELECT pr.name,u.u_date,u.room_no,d.doc_first_name,d.doc_last_name,n.nur_first_name,n.nur_last_name FROM undergoes u
                JOIN procedure pr ON pr.code=u.proc_code JOIN doctor d ON d.doc_id=u.doc_id JOIN nurse n ON n.nur_id=u.nur_id WHERE u.pat_id=? ORDER BY u.u_date DESC LIMIT 10''', (record_id,)).fetchall()
            fields.append('care records: ' + ('; '.join(f"{j['name']} on {j['u_date']} in room {j['room_no']} with {j['doc_first_name']} {j['doc_last_name']} and {j['nur_first_name']} {j['nur_last_name']}" for j in journeys) if journeys else 'none recorded'))
        if not fields:
            fields = [f"record ID {record_id}", f"phone {row[phone]}", f"address {row[address]}"]
        return {'answer': f"{name}: " + '; '.join(fields) + '.', 'sources': [table] + (['appointment'] if 'appointment' in lowered else []) + (['prescribes', 'medication'] if any(t in lowered for t in ('prescription', 'medication', 'medicine', 'drug')) else []) + (['undergoes', 'procedure'] if any(t in lowered for t in ('procedure', 'care', 'journey', 'undergoes')) else []), 'mode': 'live-sql-lookup', 'proposal': None, 'context': new_context}
    return None


def answer_rag(question, context=None):
    counts = _counts()
    lowered = question.casefold()
    if re.fullmatch(r'\s*(hi|hello|hey|good\s+morning|good\s+afternoon|good\s+evening)\s*[!.?]*\s*', lowered):
        return {'answer': 'Hi! I can look up clinic records, summarize today’s activity, check room availability, or draft an appointment. What would you like to know?',
                'sources': [], 'mode': 'conversation', 'proposal': None}
    if legacy_conn and any(word in lowered for word in ('assign', 'schedule', 'book', 'reschedule')) and any(word in lowered for word in ('legacy', 'original database', 'old database')):
        return {'answer': 'The legacy database is connected as read-only. Appointment and care-assignment writes are drafted against the fictional demo database only.',
                'sources': ['legacy database', 'demo database'], 'mode': 'action-draft', 'proposal': None}
    operation = None
    action_intent = bool(re.search(r'\b(assign|schedule|book|reserve|arrange|create|make|reschedule|move|need|want)\b|set\s+up|\b(slot|appointment)\b.*\b(for|with)\b', lowered))
    if action_intent:
        operation = _parse_operation(question)
    if operation:
        if operation.get('error'):
            return {'answer': operation['error'], 'sources': [], 'mode': 'action-draft', 'proposal': None}
        operation = _valid_operation(operation)
        if operation.get('error'):
            return {'answer': operation['error'], 'sources': [], 'mode': 'action-draft', 'proposal': None}
        sources = ['demo appointment', 'demo patient', 'demo doctor'] if operation['kind'] in ('appointment', 'reschedule') else ['demo patient', 'demo doctor', 'demo nurse', 'demo room', 'demo procedure', 'demo undergoes']
        return {'answer': _draft_summary(operation), 'sources': sources, 'mode': 'action-draft', 'proposal': operation}

    if any(term in lowered for term in ('overview', 'summary', 'scenario', 'status', 'activity', 'activities', 'dashboard', 'overall', 'today')):
        result = _overview(counts)
        result.update(mode='live-sql-summary', proposal=None)
        return result

    direct = _record_context(question, context)
    if direct:
        return direct

    documents = _documents()
    asked_table = next((table for key, table in {
        'patient': 'patients', 'people': 'patients', 'doctor': 'doctors', 'nurse': 'nurses',
        'appointment': 'appointments', 'room': 'rooms', 'medication': 'medications',
        'department': 'departments', 'procedure': 'procedures', 'prescription': 'prescriptions',
        'journey': 'care journeys', 'undergoes': 'care journeys',
    }.items() if key in lowered), None)
    if asked_table and any(term in lowered for term in ('count', 'many', 'number', 'total', 'how much')):
        singular = {'patients': 'patient', 'doctors': 'doctor', 'nurses': 'nurse', 'appointments': 'appointment',
                    'rooms': 'room', 'medications': 'medication', 'departments': 'department',
                    'procedures': 'procedure', 'prescriptions': 'prescription', 'care journeys': 'care journey'}[asked_table]
        return {'answer': f"There are {counts[asked_table]} {singular} records in the connected databases.",
                'sources': [asked_table], 'mode': 'live-sql-aggregate', 'proposal': None}
    if 'room' in lowered and ('available' in lowered or 'free' in lowered or 'availability' in lowered):
        rooms = []
        for database, prefix in ((conn, 'demo'), (legacy_conn, 'legacy')):
            if database:
                rooms.extend((prefix, row) for row in database.execute('SELECT room_no,room_type FROM room WHERE available=1 ORDER BY room_no LIMIT 20').fetchall())
        listing = ', '.join(f"{source} {row['room_no']} ({row['room_type']})" for source, row in rooms[:30]) or 'none are marked available'
        return {'answer': f"{len(rooms)} rooms are marked available across the connected databases: {listing}.",
                'sources': ['demo room'] + (['legacy room'] if legacy_conn else []), 'mode': 'live-sql-filter', 'proposal': None}

    ranked = _bm25(question, documents)
    mode = 'hybrid-bm25-local'
    if _provider_enabled() and ranked:
        try:
            ranked = _semantic_rerank(question, ranked)
            mode = 'hybrid-bm25+embeddings'
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
            # Keep the chatbot useful if a configured model service is temporarily unavailable.
            mode = 'hybrid-bm25-fallback'
    selected = [doc for _, doc in ranked[:8]]
    if not selected:
        return {'answer': 'I could not retrieve matching records. Try a table or record ID, or ask for the current scenario.',
                'sources': [], 'mode': mode, 'proposal': None}
    sources = sorted({doc['source'] for doc in selected})
    if _provider_enabled():
        try:
            answer = _generated_answer(question, selected)
            mode += '+grounded-generation'
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, OSError):
            answer = 'Retrieved records: ' + '; '.join(f"[{doc['source']}] {doc['text']}" for doc in selected)
            mode += '-generation-fallback'
    else:
        answer = f"I retrieved {len(selected)} relevant records: " + '; '.join(f"[{doc['source']}] {doc['text']}" for doc in selected)
    return {'answer': answer + ' This is operational context, not medical advice.', 'sources': sources,
            'mode': mode, 'proposal': None}


def answer_question(question):
    """Compatibility wrapper returning only the answer text."""
    return answer_rag(question)['answer']


def execute_operation(operation):
    """Execute a previously confirmed appointment or care assignment draft."""
    operation = _valid_operation(operation)
    if not operation or operation.get('error'):
        raise ValueError(operation.get('error', 'No pending operation to confirm.'))
    with conn:
        if operation['kind'] == 'reschedule':
            conn.execute('UPDATE appointment SET appointment_date=? WHERE app_id=?', (operation['date'], operation['appointment_id']))
            return {'message': f"Appointment {operation['appointment_id']} was moved to {operation['date']}.", 'sources': ['appointment']}
        if operation['kind'] == 'appointment':
            cursor = conn.execute('INSERT INTO appointment(pat_id,doc_id,appointment_date) VALUES(?,?,?)',
                                  (operation['patient_id'], operation['doctor_id'], operation['date']))
            return {'message': f"Appointment {cursor.lastrowid} was created for {operation['date']}.", 'sources': ['appointment']}
        conn.execute('INSERT INTO undergoes(pat_id,proc_code,u_date,doc_id,nur_id,room_no) VALUES(?,?,?,?,?,?)',
                     (operation['patient_id'], operation['proc_code'], operation['date'], operation['doctor_id'],
                      operation['nurse_id'], operation['room_no']))
        return {'message': 'The care assignment was saved.', 'sources': ['undergoes', 'patient', 'doctor', 'nurse', 'room', 'procedure']}
