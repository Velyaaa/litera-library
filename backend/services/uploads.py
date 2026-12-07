"""Validate file contents, not caller-supplied MIME types or names."""
from io import BytesIO
from pathlib import PurePosixPath
import warnings
import zipfile
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from fastapi import HTTPException
from PIL import Image, UnidentifiedImageError
from pypdf import PdfReader
from pypdf.errors import PdfReadError

BOOK_LIMIT = 50 * 1024 * 1024
COVER_LIMIT = 5 * 1024 * 1024


def bounded_file(upload, limit):
    stream = upload.file
    stream.seek(0, 2)
    size = stream.tell()
    stream.seek(0)
    if not size:
        raise HTTPException(400, 'Файл порожній.')
    if size > limit:
        raise HTTPException(413, f'Файл перевищує обмеження {limit // 1024 // 1024} МБ.')
    return stream, size


def validate_book(upload):
    stream, size = bounded_file(upload, BOOK_LIMIT)
    suffix = PurePosixPath(upload.filename or '').suffix.lower()
    try:
        if suffix == '.pdf':
            if stream.read(5) != b'%PDF-':
                raise ValueError()
            stream.seek(0)
            reader = PdfReader(stream, strict=True)
            if reader.is_encrypted or len(reader.pages) < 1 or len(reader.pages) > 10000:
                raise ValueError()
            root = reader.trailer['/Root']
            names = root.get('/Names')
            names = names.get_object() if names is not None else {}
            if '/OpenAction' in root or '/AA' in root or '/JavaScript' in names:
                raise ValueError()
            media_type = 'application/pdf'
        elif suffix == '.epub':
            with zipfile.ZipFile(stream) as archive:
                entries = archive.infolist()
                if len(entries) > 3000 or sum(i.file_size for i in entries) > 200 * 1024 * 1024:
                    raise ValueError()
                names = set()
                for entry in entries:
                    path = PurePosixPath(entry.filename)
                    if (path.is_absolute() or '..' in path.parts or '\\' in entry.filename
                            or entry.flag_bits & 1 or entry.filename in names):
                        raise ValueError()
                    names.add(entry.filename)
                if archive.getinfo('mimetype').file_size > 128 or archive.read('mimetype') != b'application/epub+zip':
                    raise ValueError()
                if archive.getinfo('META-INF/container.xml').file_size > 1024 * 1024:
                    raise ValueError()
                container = ElementTree.fromstring(archive.read('META-INF/container.xml'))
                rootfile = container.find('.//{urn:oasis:names:tc:opendocument:xmlns:container}rootfile')
                if rootfile is None:
                    raise ValueError()
                package_path = rootfile.attrib.get('full-path', '')
                if archive.getinfo(package_path).file_size > 2 * 1024 * 1024:
                    raise ValueError()
                package = ElementTree.fromstring(archive.read(package_path))
                namespace = '{http://www.idpf.org/2007/opf}'
                manifest = package.find(namespace + 'manifest')
                spine = package.find(namespace + 'spine')
                if manifest is None or spine is None or not list(spine):
                    raise ValueError()
                items = {item.attrib.get('id'): item for item in manifest}
                for reference in spine:
                    item = items.get(reference.attrib.get('idref'))
                    if item is None or 'scripted' in item.attrib.get('properties', '').split():
                        raise ValueError()
                    href = item.attrib.get('href', '').split('#')[0]
                    if not href or (PurePosixPath(package_path).parent / href).as_posix() not in names:
                        raise ValueError()
                media_type = 'application/epub+zip'
        else:
            raise HTTPException(415, 'Підтримуються лише PDF та EPUB.')
    except (ValueError, KeyError, zipfile.BadZipFile, PdfReadError, DefusedXmlException,
            ElementTree.ParseError, EOFError, OSError) as exc:
        raise HTTPException(400, 'Файл пошкоджений, захищений або не відповідає формату PDF/EPUB.') from exc
    stream.seek(0)
    return stream, size, suffix, media_type


def validate_cover(upload):
    stream, _ = bounded_file(upload, COVER_LIMIT)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(stream) as source:
                if source.format not in ('JPEG', 'PNG') or source.width * source.height > 20000000:
                    raise ValueError()
                source.load()
                image = source.convert('RGBA' if 'A' in source.getbands() else 'RGB')
                image.thumbnail((1600, 2400))
                output = BytesIO()
                extension, media_type = ('.png', 'image/png') if image.mode == 'RGBA' else ('.jpg', 'image/jpeg')
                image.save(output, format='PNG' if extension == '.png' else 'JPEG', optimize=True)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise HTTPException(400, 'Обкладинка має бути коректним зображенням JPEG або PNG до 20 мегапікселів.') from None
    size = output.tell()
    output.seek(0)
    return output, size, extension, media_type
