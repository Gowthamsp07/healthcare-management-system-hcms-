from flask_restful import Resource

from package.model import conn


class Common(Resource):
    """Aggregate dashboard counters with one SQL statement."""

    def get(self):
        return conn.execute('''SELECT
            (SELECT COUNT(*) FROM patient) AS patient,
            (SELECT COUNT(*) FROM doctor) AS doctor,
            (SELECT COUNT(*) FROM appointment) AS appointment,
            (SELECT COUNT(*) FROM medication) AS medication,
            (SELECT COUNT(*) FROM department) AS department,
            (SELECT COUNT(*) FROM nurse) AS nurse,
            (SELECT COUNT(*) FROM room) AS room,
            (SELECT COUNT(*) FROM procedure) AS procedure,
            (SELECT COUNT(*) FROM prescribes) AS prescribes,
            (SELECT COUNT(*) FROM undergoes) AS undergoes''').fetchone()
