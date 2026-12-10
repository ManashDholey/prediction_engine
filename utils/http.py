from flask import abort, request


def json_object():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        abort(400, description='Expected a JSON object')
    return payload
