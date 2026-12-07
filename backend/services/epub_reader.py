"""Prepare EPUB documents for an inert, network-isolated reader iframe."""
from collections import OrderedDict
from io import BytesIO
from threading import Lock
from urllib.parse import unquote
import posixpath
import re
import zipfile
from xml.parsers.expat import ExpatError
from defusedxml import minidom
from defusedxml.common import DefusedXmlException
from fastapi import HTTPException
from backend.services.storage import StorageMissing

CSP = ("default-src 'none'; img-src blob: data:; style-src 'unsafe-inline' blob:; "
       "font-src blob: data:; media-src 'none'; connect-src 'none'; frame-src 'none'; "
       "object-src 'none'; base-uri 'none'; form-action 'none'")
_cache = OrderedDict()
_cache_lock = Lock()
CACHE_BYTES = 64 * 1024 * 1024


def local_resource(value, entry):
    value = value.strip()
    if re.fullmatch(r'data:image/(png|jpeg|gif|webp);base64,[a-zA-Z0-9+/=\s]+', value):
        return True
    decoded = unquote(unquote(value)).replace('\\', '/')
    clean = re.sub(r'[\x00-\x20]', '', decoded)
    if clean.startswith('/') or re.match(r'^[^/#?]*:', clean):
        return False
    path = decoded.split('#', 1)[0].split('?', 1)[0]
    resolved = posixpath.normpath(posixpath.join(posixpath.dirname(entry), path))
    return not resolved.startswith('../') and not resolved.startswith('/')


def sanitize_xml(data, entry, content=False):
    if len(data) > 5 * 1024 * 1024:
        raise ValueError('Oversized XML document')
    document = minidom.parseString(data, forbid_entities=True, forbid_external=True)
    for node in list(document.childNodes):
        if node.nodeType == node.DOCUMENT_TYPE_NODE:
            document.removeChild(node)
    for element in list(document.getElementsByTagName('*')):
        name = (element.localName or element.tagName).lower()
        if name in ('script', 'iframe', 'frame', 'frameset', 'object', 'embed', 'form',
                    'input', 'button', 'textarea', 'select', 'base', 'audio', 'video') or (content and name == 'meta'):
            if element.parentNode:
                element.parentNode.removeChild(element)
            continue
        for attribute in list(element.attributes.values()):
            attr = attribute.name.lower()
            if attr.startswith('on') or attr in ('srcdoc', 'srcset', 'xml:base', 'action', 'formaction'):
                element.removeAttribute(attribute.name)
            elif attr in ('href', 'src', 'xlink:href', 'poster', 'data') and not local_resource(attribute.value, entry):
                element.removeAttribute(attribute.name)
        if name == 'item' and element.getAttribute('media-type') in ('application/javascript', 'text/javascript'):
            element.parentNode.removeChild(element)
    if content:
        root = document.documentElement
        head = next((e for e in document.getElementsByTagName('*') if (e.localName or e.tagName).lower() == 'head'), None)
        if head is None:
            head = document.createElementNS(root.namespaceURI, 'head')
            root.insertBefore(head, root.firstChild)
        policy = document.createElementNS(root.namespaceURI, 'meta')
        policy.setAttribute('http-equiv', 'Content-Security-Policy')
        policy.setAttribute('content', CSP)
        head.insertBefore(policy, head.firstChild)
    result = document.toxml(encoding='utf-8')
    document.unlink()
    return result


def sanitize_epub(data):
    output = BytesIO()
    try:
        with zipfile.ZipFile(BytesIO(data)) as archive, zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as safe:
            entries = archive.infolist()
            if len(entries) > 3000 or sum(e.file_size for e in entries) > 200 * 1024 * 1024:
                raise ValueError()
            for entry in entries:
                path = entry.filename
                if path.startswith('/') or '..' in path.split('/') or '\\' in path or entry.flag_bits & 1:
                    raise ValueError()
                suffix = posixpath.splitext(path)[1].lower()
                if suffix in ('.js', '.mjs'):
                    continue
                content = archive.read(entry)
                if suffix in ('.xhtml', '.html', '.htm', '.svg', '.opf', '.ncx', '.xml'):
                    content = sanitize_xml(content, path, content=suffix in ('.xhtml', '.html', '.htm', '.svg'))
                safe.writestr(path, content, compress_type=zipfile.ZIP_STORED if path == 'mimetype' else zipfile.ZIP_DEFLATED)
    except (ValueError, KeyError, OSError, RuntimeError, zipfile.BadZipFile, DefusedXmlException, ExpatError) as exc:
        # Parser details and archive paths are deliberately not exposed to the client.
        raise HTTPException(422, 'Не вдалося підготувати EPUB до читання. Перевірте структуру файлу книги.') from exc
    return output.getvalue()


def reader_epub(storage, key):
    with _cache_lock:
        cached = _cache.get(key)
        if cached is not None:
            _cache.move_to_end(key)
            return cached
    try:
        response = storage.open(key)
    except StorageMissing:
        raise HTTPException(404, 'Файл книги не знайдено.') from None
    try:
        parts = []
        total = 0
        for part in response.stream(128 * 1024):
            total += len(part)
            if total > 50 * 1024 * 1024:
                raise HTTPException(413, 'Файл книги перевищує 50 МБ.')
            parts.append(part)
        cleaned = sanitize_epub(b''.join(parts))
    finally:
        response.close()
        response.release_conn()
    if len(cleaned) <= CACHE_BYTES:
        with _cache_lock:
            _cache[key] = cleaned
            while sum(len(value) for value in _cache.values()) > CACHE_BYTES:
                _cache.popitem(last=False)
    return cleaned
