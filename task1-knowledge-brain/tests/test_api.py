from fastapi.testclient import TestClient
from app.main import app

def test_health():
    with TestClient(app) as c:
        assert c.get('/health').json()['status']=='ok'

def test_question_validation():
    with TestClient(app) as c:
        assert c.post('/ask',json={'question':'x'}).status_code==422
