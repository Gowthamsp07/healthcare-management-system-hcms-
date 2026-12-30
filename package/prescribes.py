from flask_restful import Resource, request

from package.model import conn


class Prescribes(Resource):
    def get(self):
        return conn.execute('''SELECT pr.doc_id, d.doc_first_name, d.doc_last_name,
            pr.pat_id, p.pat_first_name, p.pat_last_name, pr.med_code AS code,
            pr.p_date, pr.app_id, pr.dose
            FROM prescribes pr JOIN doctor d ON d.doc_id=pr.doc_id
            JOIN patient p ON p.pat_id=pr.pat_id ORDER BY pr.p_date DESC LIMIT 500''').fetchall()

    def post(self):
        payload = request.get_json(force=True)
        conn.execute('''INSERT INTO prescribes(doc_id,pat_id,med_code,p_date,app_id,dose)
            VALUES(?,?,?,?,?,?)''', (payload['doc_id'], payload['pat_id'], payload.get('med_code', payload.get('code')),
            payload['p_date'], payload['app_id'], payload['dose']))
        conn.commit()
        return {'ok': True}, 201


class Prescribe(Resource):
    def get(self, doc_id):
        return conn.execute('SELECT doc_id,pat_id,med_code AS code,p_date,app_id,dose FROM prescribes WHERE doc_id=? ORDER BY p_date DESC LIMIT 200', (doc_id,)).fetchall()

    def delete(self, doc_id):
        payload = request.get_json(force=True)
        conn.execute('DELETE FROM prescribes WHERE doc_id=? AND pat_id=? AND med_code=? AND p_date=?',
                     (doc_id, payload['pat_id'], payload.get('med_code', payload.get('code')), payload['p_date']))
        conn.commit()
        return {'ok': True}

    def put(self, doc_id):
        payload = request.get_json(force=True)
        conn.execute('UPDATE prescribes SET app_id=?,dose=? WHERE doc_id=? AND pat_id=? AND med_code=? AND p_date=?',
                     (payload['app_id'], payload['dose'], doc_id, payload['pat_id'],
                      payload.get('med_code', payload.get('code')), payload['p_date']))
        conn.commit()
        return {'ok': True}
