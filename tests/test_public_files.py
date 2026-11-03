"""T03: solo el HTML autorizado se publica; GET y HEAD no filtran archivos."""
from pathlib import Path

import server
from http_fixture import IsolatedHTTPCase


class PublicFiles(IsolatedHTTPCase):
    def setUp(self):
        super().setUp()
        # Raiz ficticia: los secretos existen de verdad, sin tocar los del bar.
        self.root = Path(self.directory.name) / "site"
        self.root.mkdir()
        self.html = (Path(self.original_root) / "index.html").read_bytes()
        (self.root / "index.html").write_bytes(self.html)
        for name in ("guiti.db", "guiti.db-wal", "guiti.db-shm", "server.py", "copia.bak",
                     "copia.zip", "PLAN.md", ".env"):
            (self.root / name).write_bytes(b"PRIVATE-T03-CANARY")
        (self.root / "backups").mkdir()
        (self.root / "backups" / "copia.db").write_bytes(b"PRIVATE-T03-CANARY")
        (Path(self.directory.name) / "fuera.txt").write_bytes(b"PRIVATE-T03-CANARY")
        server.ROOT = str(self.root)

    def test_allowed_html_for_all_views_and_head(self):
        for path in ("/", "/index.html", "/?view=pda", "/?view=cocina", "/?view=montaditos",
                     "/index.html?view=pda"):
            with self.subTest(path=path):
                body, headers = self.request(path)
                self.assertEqual(body, self.html)
                self.assertIn("text/html", headers["Content-Type"])
                head, head_headers = self.request(path, method="HEAD")
                self.assertEqual(head, b"")
                self.assertEqual(int(head_headers["Content-Length"]), len(self.html))

    def test_private_files_directories_and_traversal_are_not_public(self):
        paths = ["/guiti.db", "/guiti.db-wal", "/guiti.db-shm", "/server.py", "/copia.bak",
                 "/copia.zip", "/PLAN.md", "/.env", "/backups/", "/backups/copia.db",
                 "/../fuera.txt", "/%2e%2e/fuera.txt", "/%2e%2e%5cfuera.txt",
                 "/..%2ffuera.txt", "/%252e%252e/fuera.txt", "/%67uiti.db",
                 "/index.html/../guiti.db", "/index.html%5c..%5cguiti.db",
                 "/index.html/", "/index.html:secreto", "/.venv/", "/tests/",
                 "/favicon.ico", "/no-existe", "/guiti.db?view=pda"]
        for path in paths:
            for method in ("GET", "HEAD"):
                with self.subTest(path=path, method=method):
                    body, _ = self.request(path, expected=404, method=method)
                    self.assertNotIn(b"PRIVATE-T03-CANARY", body)
                    if method == "HEAD":
                        self.assertEqual(body, b"")

    def test_api_still_accepts_orders_and_returns_state(self):
        kitchen, mont = self.order(7, ("Almeja Chirla (Ración)", 2), ("Montadito de lomo (Solo)", 1))
        self.assertEqual(self.batch(mont)["activated"], 0)
        self.pick(kitchen)
        self.assertEqual(self.batch(mont)["activated"], 1)
