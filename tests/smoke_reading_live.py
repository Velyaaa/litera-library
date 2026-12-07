"""Real HTTP/SQL progress and bookmark persistence on the labelled reader demo books."""
import json
import secrets
import sys
from pathlib import Path
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import httpx
from backend.db.database import SessionLocal
from backend.db.models import AuthSession, PasswordResetToken, ReadingBookmark, ReadingProgress, User


def main():
    books=json.loads(Path('tmp/reader-demo/books.json').read_text(encoding='utf-8'))
    email=f'reader-smoke-{uuid4().hex}@example.com'
    password='Reader7!'+secrets.token_urlsafe(20)
    user_id=None
    with httpx.Client(base_url='http://127.0.0.1:8000',trust_env=False,timeout=30) as client:
        try:
            response=client.post('/auth/register',json={'email':email,'full_name':'Перевірка читання','password':password})
            assert response.status_code==201,response.text
            user_id=response.json()['id']
            def login():
                response=client.post('/auth/login',json={'email':email,'password':password})
                response.raise_for_status()
                return {'Authorization':'Bearer '+response.json()['access_token']}
            headers=login()
            for format,bid in books.items():
                book=client.get('/books/'+str(bid)).json()
                payload={'format':format,'file_revision':book['file_revision'],'percent':40}
                payload.update({'page':3,'total_pages':6} if format=='PDF' else {'cfi':'epubcfi(/6/2[c0]!/4/4/1:0)'})
                response=client.put(f'/reading/{bid}/progress',headers=headers,json=payload)
                assert response.status_code==200,response.text
                response=client.post(f'/reading/{bid}/bookmarks',headers=headers,json=payload|{'label':'Моя закладка'})
                assert response.status_code==201,response.text
            assert client.get('/users/me/reading',headers=headers).json()['total']==2
            assert client.post('/auth/logout',headers=headers).status_code==200
            headers=login()
            for format,bid in books.items():
                state=client.get('/reading/'+str(bid),headers=headers).json()
                assert state['progress']['format']==format and state['progress']['percent']==40
                assert len(state['bookmarks'])==1
                if format=='PDF': assert state['progress']['position']['page']==3
                else: assert state['progress']['position']['cfi'].startswith('epubcfi(')
            client.post('/auth/logout',headers=headers)
            print('PASS: real SQL progress/bookmarks for PDF and EPUB, history, logout/login and restored positions.')
        finally:
            # Only the random synthetic account created above is disposable.
            if user_id is not None:
                with SessionLocal() as db:
                    user=db.get(User,user_id)
                    if user and user.email==email:
                        for model in (AuthSession,PasswordResetToken,ReadingBookmark,ReadingProgress):
                            db.query(model).filter_by(user_id=user_id).delete(synchronize_session=False)
                        db.query(User).filter_by(id=user_id,email=email).delete(synchronize_session=False)
                        db.commit()


if __name__=='__main__':
    main()
