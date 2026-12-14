"""Local, source-addressable datasheet and reviewed-part store."""

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class KnowledgeStore:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY, title TEXT NOT NULL, revision TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS pages (
                    document_id TEXT NOT NULL, page INTEGER NOT NULL, text TEXT NOT NULL,
                    PRIMARY KEY(document_id,page),
                    FOREIGN KEY(document_id) REFERENCES documents(id));
                CREATE TABLE IF NOT EXISTS parts (
                    mpn TEXT NOT NULL, package TEXT NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY(mpn,package));
            ''')

    @contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        try:
            with db:
                yield db
        finally:
            db.close()

    def put_document(self, digest, title, revision, pages):
        if not title or not revision or not pages or any(not isinstance(p, str) for p in pages):
            raise ValueError('Document title, revision and text pages are required')
        if len(digest) != 64 or any(c not in '0123456789abcdef' for c in digest):
            raise ValueError('Document ID must be a SHA256 digest')
        with self.connect() as db:
            if db.execute('SELECT 1 FROM documents WHERE id=?', (digest,)).fetchone():
                return digest
            db.execute('INSERT INTO documents VALUES (?,?,?)', (digest, title, revision))
            db.executemany('INSERT INTO pages VALUES (?,?,?)',
                           [(digest, number, text) for number, text in enumerate(pages, 1)])
        return digest

    def import_document(self, path, title, revision):
        from pypdf import PdfReader
        data = Path(path).read_bytes()
        from io import BytesIO
        reader = PdfReader(BytesIO(data))
        pages = [page.extract_text() or '' for page in reader.pages]
        digest = self.put_document(hashlib.sha256(data).hexdigest(), title, revision, pages)
        return {'document_id': digest, 'pages': len(pages),
                'visual_review_pages': [i for i, text in enumerate(pages, 1) if not text.strip()]}

    def get_page(self, document_id, page):
        with self.connect() as db:
            row = db.execute('''SELECT p.*, d.title, d.revision FROM pages p
                JOIN documents d ON d.id=p.document_id WHERE document_id=? AND page=?''',
                             (document_id, page)).fetchone()
        if row is None:
            raise ValueError('Source page does not exist')
        return dict(row)

    def search(self, query, limit=20):
        if not query.strip() or not 1 <= limit <= 100:
            raise ValueError('Nonempty query and limit between 1 and 100 required')
        with self.connect() as db:
            rows = db.execute('''SELECT p.document_id,p.page,p.text,d.title,d.revision
                FROM pages p JOIN documents d ON d.id=p.document_id
                WHERE instr(lower(p.text),lower(?)) > 0 ORDER BY p.document_id,p.page LIMIT ?''',
                              (query, limit)).fetchall()
        return [dict(row) for row in rows]

    def put_part(self, part):
        if not isinstance(part, dict) or not isinstance(part.get('reviewed'), bool) or not part.get('mpn') or not part.get('package'):
            raise ValueError('mpn, package and boolean reviewed are required')
        pins = part.get('pins')
        if not isinstance(pins, dict) or (part['reviewed'] and not pins):
            raise ValueError('Reviewed parts require a nonempty pin map')
        if not isinstance(part.get('facts', []), list):
            raise ValueError('Facts must be a list')
        facts = list(pins.values()) + part.get('facts', [])
        if not facts:
            raise ValueError('At least one sourced pin or fact is required')
        for fact in facts:
            if not isinstance(fact, dict):
                raise ValueError('Each fact must be an object')
            source = fact.get('source', {})
            if not isinstance(source, dict) or not source.get('document_id') or type(source.get('page')) is not int or source['page'] < 1:
                raise ValueError('Every pin and fact requires a document and page source')
            self.get_page(source['document_id'], source['page'])
        if any(not str(number).strip() or not pin.get('name') for number, pin in pins.items()):
            raise ValueError('Pins require numbers and names')
        with self.connect() as db:
            db.execute('INSERT OR REPLACE INTO parts VALUES (?,?,?)',
                       (part['mpn'], part['package'], json.dumps(part, ensure_ascii=False)))
        return {'mpn': part['mpn'], 'package': part['package'], 'reviewed': part['reviewed']}

    def get_part(self, mpn, package, require_reviewed=False):
        with self.connect() as db:
            row = db.execute('SELECT data FROM parts WHERE mpn=? AND package=?', (mpn, package)).fetchone()
        if row is None:
            raise ValueError(f'Unknown part {mpn}/{package}')
        part = json.loads(row['data'])
        if require_reviewed and not part['reviewed']:
            raise ValueError(f'Part {mpn}/{package} needs review')
        return part
