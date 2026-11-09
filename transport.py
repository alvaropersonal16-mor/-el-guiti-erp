"""Waitress con ciclo de vida explícito para Windows y pruebas aisladas."""
import os
import socket
import threading

from waitress import create_server
from waitress import wasyncore
from waitress.channel import HTTPChannel
from waitress.parser import HTTPRequestParser, ParsingError


class StrictParser(HTTPRequestParser):
    def parse_header(self, header_plus):
        super().parse_header(header_plus)
        if self.chunked:
            raise ParsingError('Transfer-Encoding no admitido')


class StrictChannel(HTTPChannel):
    parser_class = StrictParser


class HTTPServer:
    def __init__(self, app, host='127.0.0.1', port=8765, *, local_demo=False):
        self._stop = threading.Event()
        self._map = {}
        self._app = app
        self._ticker = None
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            if os.name == 'nt':
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            sock.bind((host, port))
            self.server_address = sock.getsockname()
            self.server_port = self.server_address[1]
            self._server = create_server(app, sockets=[sock], map=self._map,
                                        threads=8, channel_timeout=15,
                                        max_request_body_size=100002,
                                        max_request_header_size=16384,
                                        clear_untrusted_proxy_headers=not local_demo,
                                        expose_tracebacks=False)
            # DEMO must see the original proxy headers to reject the request.
            # Waitress otherwise removes this evidence before the Flask guard.
            self._server.channel_class = StrictChannel
        except BaseException:
            sock.close()
            raise

    def _tick_loop(self):
        # Tareas periódicas (solo ERP): activación de pedidos, impresión, recordatorios.
        import erp_jobs
        while not self._stop.wait(self._app.config.get('TICK_SECONDS', 5)):
            with self._app.app_context():
                erp_jobs.tick()

    def serve_forever(self):
        if self._app.config.get('ERP_SIMULATION') and self._ticker is None:
            self._ticker = threading.Thread(target=self._tick_loop, name='guiti-jobs', daemon=True)
            self._ticker.start()
        while not self._stop.is_set():
            wasyncore.loop(timeout=0.1, count=1, map=self._map)

    def shutdown(self):
        self._stop.set()
        if self._ticker is not None and self._ticker is not threading.current_thread():
            self._ticker.join(timeout=10)

    def server_close(self):
        self.shutdown()
        self._server.task_dispatcher.shutdown()
        wasyncore.close_all(self._map)
