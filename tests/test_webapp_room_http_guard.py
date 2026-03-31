from webapp import app


app.config['TESTING'] = True


def test_discard_rejects_when_room_id_is_attached():
    with app.test_client() as client:
        response = client.post('/discard', data={'room_id': 'AB12CD'})
    assert response.status_code == 409
    payload = response.get_json()
    assert payload['code'] == 'SOCKET_REQUIRED'


def test_apply_call_rejects_when_room_id_is_attached():
    with app.test_client() as client:
        response = client.post('/apply_call', json={'room_id': 'AB12CD'})
    assert response.status_code == 409
    payload = response.get_json()
    assert payload['code'] == 'SOCKET_REQUIRED'


def test_check_agari_rejects_when_room_id_is_attached():
    with app.test_client() as client:
        response = client.post('/check_agari', json={'room_id': 'AB12CD'})
    assert response.status_code == 409
    payload = response.get_json()
    assert payload['code'] == 'SOCKET_REQUIRED'


def test_apply_ankan_rejects_when_room_id_is_attached():
    with app.test_client() as client:
        response = client.post('/apply_ankan', json={'room_id': 'AB12CD'})
    assert response.status_code == 409
    payload = response.get_json()
    assert payload['code'] == 'SOCKET_REQUIRED'
