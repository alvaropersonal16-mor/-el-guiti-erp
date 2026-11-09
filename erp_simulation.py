"""Aislamiento explícito ERP: bases nuevas o simulaciones propias identificadas."""
import secrets
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


class SimulationWorkspace:
    """Posee una base temporal nueva y comprueba su identidad antes de cada arranque."""

    def __init__(self, *, keep=False, resume=None):
        self._directory = None
        self._persistent = bool(keep or resume)
        if resume is not None:
            directory = Path(resume)
            if directory.is_symlink():
                raise ValueError('La carpeta de simulación no puede ser un enlace')
            directory = directory.resolve(strict=True)
            if directory.parent != Path(tempfile.gettempdir()).resolve() or not directory.name.startswith('el-guiti-erp-'):
                raise ValueError('Solo se pueden reabrir simulaciones temporales propias')
            marker = directory / 'simulation.identity'
            if marker.is_symlink() or not marker.is_file():
                raise ValueError('Falta la identidad de la simulación')
            self._identity = marker.read_text(encoding='ascii').strip()
            if len(self._identity) != 64 or any(ch not in '0123456789abcdef' for ch in self._identity):
                raise ValueError('Identidad de simulación inválida')
            self.path = directory / 'simulacion.db'
            self.verify()
            return
        if self._persistent:
            directory = Path(tempfile.mkdtemp(prefix='el-guiti-erp-'))
        else:
            self._directory = tempfile.TemporaryDirectory(prefix='el-guiti-erp-')
            directory = Path(self._directory.name)
        self.path = directory / 'simulacion.db'
        self._identity = secrets.token_hex(32)
        # Reservar el archivo de forma exclusiva antes de permitir que SQLite lo abra.
        with self.path.open('xb'):
            pass
        try:
            with closing(sqlite3.connect(self.path)) as db, db:
                db.execute('CREATE TABLE erp_simulation_identity(token TEXT NOT NULL)')
                db.execute('INSERT INTO erp_simulation_identity VALUES(?)', (self._identity,))
            if self._persistent:
                (directory / 'simulation.identity').write_text(self._identity, encoding='ascii')
        except BaseException:
            if self._directory is not None:
                self._directory.cleanup()
            else:
                (directory / 'simulation.identity').unlink(missing_ok=True)
                self.path.unlink(missing_ok=True)
                directory.rmdir()
            raise

    def verify(self):
        """Verificar sin escritura: una base sustituida o sin marca se rechaza."""
        if self.path.is_symlink() or not self.path.is_file():
            raise ValueError('Base de simulación ausente o sustituida')
        try:
            with closing(sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True)) as db:
                rows = db.execute('SELECT token FROM erp_simulation_identity').fetchall()
                if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='erp_products'").fetchone():
                    # La carta es editable: solo se rechazan simulaciones antiguas con
                    # la carta sintética («Producto cocina 01»…).
                    import re
                    names = [row[0] for row in db.execute('SELECT name FROM erp_products')]
                    if any(re.fullmatch(r'Producto (cocina|montaditos|barra) \d\d', name) for name in names):
                        raise ValueError('La simulación usa la carta sintética antigua')
        except sqlite3.Error as exc:
            raise ValueError('Base de simulación no reconocida') from exc
        if rows != [(self._identity,)]:
            raise ValueError('La base no pertenece a esta simulación')

    def create_server(self, port=0, *, local_demo=False, lan_networks=None, host='127.0.0.1', lan_hostnames=()):
        """Por defecto solo escucha en loopback. Con `lan_networks` (redes privadas) escucha en la red
        local del bar, exige inicio de sesión y rechaza cualquier cliente fuera de esas redes."""
        self.verify()
        from run_demo import create_server
        return create_server(self.path, host=host, port=port, local_demo=local_demo, erp_workspace=self,
                             lan_networks=lan_networks, lan_hostnames=lan_hostnames)

    def close(self):
        if self._directory is not None:
            self._directory.cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
