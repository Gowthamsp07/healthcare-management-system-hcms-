from flask_restful import Resource, request

from package.model import conn


class Undergoess(Resource):
    def get(self):
        return conn.execute('''SELECT u.doc_id, d.doc_first_name, d.doc_last_name,
            u.pat_id, p.pat_first_name, p.pat_last_name, u.proc_code, u.u_date,
            u.nur_id, n.nur_first_name, n.nur_last_name, u.room_no
            FROM undergoes u JOIN doctor d ON d.doc_id=u.doc_id
            JOIN patient p ON p.pat_id=u.pat_id JOIN nurse n ON n.nur_id=u.nur_id
            ORDER BY u.u_date DESC LIMIT 500''').fetchall()

    def post(self):
        payload = request.get_json(force=True)
        conn.execute('''INSERT INTO undergoes(pat_id,proc_code,u_date,doc_id,nur_id,room_no)
            VALUES(?,?,?,?,?,?)''', (payload['pat_id'], payload['proc_code'], payload['u_date'],
            payload['doc_id'], payload['nur_id'], payload['room_no']))
        conn.commit()
        return {'ok': True}, 201


class Undergoes(Resource):
    def get(self, pat_id):
        return conn.execute('SELECT * FROM undergoes WHERE pat_id=? ORDER BY u_date DESC LIMIT 100', (pat_id,)).fetchall()

    def delete(self, pat_id):
        payload = request.get_json(force=True)
        conn.execute('DELETE FROM undergoes WHERE pat_id=? AND proc_code=? AND u_date=?',
                     (pat_id, payload['proc_code'], payload['u_date']))
        conn.commit()
        return {'ok': True}

    def put(self, pat_id):
        payload = request.get_json(force=True)
        conn.execute('''UPDATE undergoes SET doc_id=?,nur_id=?,room_no=?
            WHERE pat_id=? AND proc_code=? AND u_date=?''',
            (payload['doc_id'], payload['nur_id'], payload['room_no'], pat_id,
             payload['proc_code'], payload['u_date']))
        conn.commit()
        return {'ok': True}
