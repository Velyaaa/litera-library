import json
from io import BytesIO
import zipfile
import pytest
from backend.db.models import Book, ReadingBookmark, ReadingProgress, User
from backend.core.security import hash_password
from tests.test_auth import login
from tests.test_catalog import catalogue, create_book, upload, publish, epub_bytes
from backend.services.epub_reader import sanitize_epub


@pytest.fixture
def readable(catalogue):
    client,factory,storage,headers=catalogue
    book=create_book(client,headers)
    upload(client,headers,book['id'])
    book=publish(client,headers,book['id'])
    return catalogue,book


def pdf_position(book,**changes):
    return {'file_revision':book['file_revision'],'format':'PDF','page':2,'total_pages':5,'percent':25}|changes


def reader_account(client,email):
    data={'email':email,'full_name':'Другий Читач','password':'Password123'}
    assert client.post('/auth/register',json=data).status_code==201
    return login(client,data)


def test_progress_roundtrip_and_isolation(readable):
    (client,factory,storage,headers),book=readable
    path=f'/reading/{book["id"]}'
    assert client.get(path).status_code==401
    assert client.get(path,headers=headers).json()['progress'] is None
    response=client.put(path+'/progress',headers=headers,json=pdf_position(book))
    assert response.status_code==200,response.text
    assert response.json()['position']['page']==2
    assert client.get(path,headers=headers).json()['progress']['percent']==25
    other=reader_account(client,'other@example.com')
    assert client.get(path,headers=other).json()['progress'] is None
    assert client.get('/users/me/reading',headers=other).json()['total']==0
    assert client.get('/users/me/reading',headers=headers).json()['items'][0]['book']['id']==book['id']
    for page in [3,1,5]:
        assert client.put(path+'/progress',headers=headers,json=pdf_position(book,page=page)).status_code==200
    with factory() as db:
        assert db.query(ReadingProgress).count()==1
        assert json.loads(db.query(ReadingProgress).one().locator_data)['page']==5


@pytest.mark.parametrize('changes',[
 {'page':0},{'page':6},{'page':None},{'total_pages':None},{'total_pages':10001},
 {'cfi':'epubcfi(/6/2!/4/2)'},{'percent':-1},{'percent':101},{'format':'TXT'},
 {'file_revision':'invalid'},{'user_id':999},
])
def test_invalid_progress(readable,changes):
    (client,_,_,headers),book=readable
    assert client.put(f'/reading/{book["id"]}/progress',headers=headers,json=pdf_position(book,**changes)).status_code==422


def test_bookmarks_are_private_and_deduplicated(readable):
    (client,factory,_,headers),book=readable
    path=f'/reading/{book["id"]}/bookmarks'
    data=pdf_position(book,label='Розділ для повторення')
    first=client.post(path,headers=headers,json=data)
    assert first.status_code==201,first.text
    bid=first.json()['id']
    second=client.post(path,headers=headers,json=data|{'label':'Нова назва'})
    assert second.json()['id']==bid
    state=client.get(f'/reading/{book["id"]}',headers=headers).json()
    assert len(state['bookmarks'])==1 and state['bookmarks'][0]['label']=='Нова назва'
    other=reader_account(client,'bookmark-other@example.com')
    assert client.delete(path+'/'+str(bid),headers=other).status_code==404
    assert client.delete(path+'/'+str(bid),headers=headers).status_code==204
    assert client.delete(path+'/'+str(bid),headers=headers).status_code==404


def test_file_replacement_resets_positions_not_metadata(readable):
    (client,_,_,headers),book=readable
    path=f'/reading/{book["id"]}'
    client.put(path+'/progress',headers=headers,json=pdf_position(book))
    client.post(path+'/bookmarks',headers=headers,json=pdf_position(book,label='Місце'))
    client.patch('/admin/books/'+str(book['id']),headers=headers,json={'description':'Оновлена анотація'})
    assert not client.get(path,headers=headers).json()['stale']
    upload(client,headers,book['id'],epub_bytes(),'updated.epub')
    state=client.get(path,headers=headers).json()
    assert state['stale'] and state['progress'] is None and state['bookmarks']==[]
    assert client.put(path+'/progress',headers=headers,json=pdf_position(book)).status_code==409
    current=client.get('/books/'+str(book['id'])).json()
    epub={'file_revision':current['file_revision'],'format':'EPUB','cfi':'epubcfi(/6/2!/4/2/1:10)','percent':37}
    assert client.put(path+'/progress',headers=headers,json=epub).status_code==200
    assert not client.get(path,headers=headers).json()['stale']
    assert client.get('/users/me/reading',headers=headers).json()['items'][0]['percent']==37


def test_hidden_book_cannot_leak_reader_state(readable):
    (client,_,_,headers),book=readable
    path=f'/reading/{book["id"]}'
    client.put(path+'/progress',headers=headers,json=pdf_position(book))
    client.patch('/admin/books/'+str(book['id']),headers=headers,json={'is_public':False})
    assert client.get(path,headers=headers).status_code==404
    assert client.put(path+'/progress',headers=headers,json=pdf_position(book)).status_code==404
    assert client.post(path+'/bookmarks',headers=headers,json=pdf_position(book,label='Місце')).status_code==404
    assert client.get('/users/me/reading',headers=headers).json()['total']==0


def test_delete_book_with_saved_progress(readable):
    (client,factory,_,headers),book=readable
    path=f'/reading/{book["id"]}'
    client.put(path+'/progress',headers=headers,json=pdf_position(book))
    client.post(path+'/bookmarks',headers=headers,json=pdf_position(book,label='Місце'))
    assert client.delete('/admin/books/'+str(book['id']),headers=headers).status_code==204
    with factory() as db:
        assert db.query(ReadingProgress).count()==0
        assert db.query(ReadingBookmark).count()==0


@pytest.mark.parametrize('cfi',['https://evil.example','javascript:alert(1)','epubcfi(<script>)','epubcfi(/6/2\n)'])
def test_invalid_epub_positions(catalogue,cfi):
    client,_,_,headers=catalogue
    book=create_book(client,headers)
    upload(client,headers,book['id'],epub_bytes(),'book.epub')
    book=publish(client,headers,book['id'])
    data={'format':'EPUB','file_revision':book['file_revision'],'cfi':cfi,'percent':10}
    assert client.put(f'/reading/{book["id"]}/progress',headers=headers,json=data).status_code==422


def test_format_mismatch(readable):
    (client,_,_,headers),book=readable
    data={'format':'EPUB','file_revision':book['file_revision'],'cfi':'epubcfi(/6/2!/4/2)','percent':10}
    assert client.put(f'/reading/{book["id"]}/progress',headers=headers,json=data).status_code==422


def replace_chapter(data,chapter):
    output=BytesIO()
    with zipfile.ZipFile(BytesIO(data)) as source,zipfile.ZipFile(output,'w') as destination:
        for item in source.infolist():
            destination.writestr(item.filename,chapter if item.filename=='OPS/chapter.xhtml' else source.read(item))
    return output.getvalue()


def test_epub_is_sanitized_and_network_isolated(catalogue):
    client,_,_,headers=catalogue
    chapter='''<html xmlns="http://www.w3.org/1999/xhtml"><head><meta http-equiv="refresh" content="0;url=https://evil.example"/><script>parent.stolen=true</script></head><body onload="alert(1)" xml:base="https://evil.example"><p>Збережений текст</p><iframe src="https://evil.example"/><img src="https://evil.example/pixel" onerror="alert(1)"/><a href="javascript:alert(1)">Посилання</a><form action="/auth/login"><input name="secret"/></form></body></html>'''
    data=replace_chapter(epub_bytes(),chapter)
    book=create_book(client,headers)
    assert upload(client,headers,book['id'],data,'book.epub').status_code==200
    assert client.get(f'/books/{book["id"]}/reader-file').status_code==404
    publish(client,headers,book['id'])
    response=client.get(f'/books/{book["id"]}/reader-file')
    assert response.status_code==200,response.text
    with zipfile.ZipFile(BytesIO(response.content)) as archive:
        safe=archive.read('OPS/chapter.xhtml').decode()
    for unsafe in ('<script','<iframe','<form','onload=','onerror=','javascript:','https://evil.example','xml:base'):
        assert unsafe not in safe
    assert 'Збережений текст' in safe and 'Content-Security-Policy' in safe and "connect-src 'none'" in safe
    # Cached content must still be protected by current publication visibility.
    client.patch('/admin/books/'+str(book['id']),headers=headers,json={'is_public':False})
    assert client.get(f'/books/{book["id"]}/reader-file').status_code==404


def test_epub_external_entities_rejected():
    evil='''<!DOCTYPE html [<!ENTITY xxe SYSTEM "file:///etc/passwd">]><html xmlns="http://www.w3.org/1999/xhtml"><body>&xxe;</body></html>'''
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        sanitize_epub(replace_chapter(epub_bytes(),evil))
    assert exc.value.status_code==422


def test_epub_cfi_not_limited_to_old_255_character_column(catalogue):
    client,_,_,headers=catalogue
    book=create_book(client,headers)
    upload(client,headers,book['id'],epub_bytes(),'book.epub')
    book=publish(client,headers,book['id'])
    cfi='epubcfi(/6/2!/'+('4/2/'*90)+'1:10)'
    data={'format':'EPUB','file_revision':book['file_revision'],'cfi':cfi,'percent':10,'label':'Довга позиція'}
    response=client.post(f'/reading/{book["id"]}/bookmarks',headers=headers,json=data)
    assert response.status_code==201,response.text
    assert response.json()['position']['cfi']==cfi


def test_module_worker_mime_is_javascript():
    import mimetypes
    import backend.main as main
    assert mimetypes.guess_type('pdf.worker.mjs')[0] == 'text/javascript'
