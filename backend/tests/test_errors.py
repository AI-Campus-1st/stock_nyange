'''오류 응답 형식 테스트 (app/errors.py)'''

import pytest


def test_validation_error_uses_service_format(client):
    '''요청 형식 검사 실패도 {"error": ...} 형식, 잘못된 필드 이름만 응답하고 입력 값은 돌려주지 않음'''
    res = client.post('/api/bug-reports', json={'category': '오류가 나요', 'content': '비밀-입력값'})
    assert res.status_code == 422
    body = res.json()
    assert set(body) == {'error'}
    assert body['error']['code'] == 'VALIDATION_ERROR' and body['error']['message'] == '입력 값을 확인해 주세요'
    assert 'category' in body['error']['fields']
    assert '비밀-입력값' not in res.text


def test_missing_field_and_query_error(client):
    res = client.post('/api/learn/lessons/today/start', json={'kind': 'later'})
    assert res.json()['error'] == {'code': 'VALIDATION_ERROR', 'message': '입력 값을 확인해 주세요', 'fields': ['kind']}
    res = client.get('/api/me/coin-history?limit=0')
    assert res.status_code == 422 and res.json()['error']['fields'] == ['limit']


@pytest.mark.parametrize('raw', [
    b'{"question": "\xff"}',  # UTF-8이 아닌 문자 (FastAPI 400)
    b'{not json',  # JSON 문법 오류 (FastAPI 검사 오류 json_invalid)
])
def test_unparsable_body(client, raw):
    res = client.post('/api/chat', content=raw, headers={'Content-Type': 'application/json'})
    assert res.status_code == 400
    assert res.json() == {'error': {'code': 'INVALID_BODY', 'message': '요청 형식이 올바르지 않아요'}}


def test_unknown_path_keeps_default_format(client):
    '''없는 경로 404는 기본 형식 유지 (화면의 개발용 준비 중 판별)'''
    res = client.get('/api/no-such-path')
    assert res.status_code == 404 and 'error' not in res.json()
