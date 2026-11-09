"""Impresión de tickets: composición de texto y envío ESC/POS.

Funcionamiento de referencia (Odoo «preparation printers», Simphony «print classes»,
Ágora/Lightspeed): impresoras térmicas de red que reciben ESC/POS en crudo por TCP,
normalmente en el puerto 9100. Aquí solo se admiten IP literales de red local o
loopback, nunca nombres ni direcciones públicas. La impresora «virtual» guarda el
ticket como texto, para la demo sin hardware.
"""
import ipaddress
import socket
import time
from pathlib import Path

ESC, GS = b'\x1b', b'\x1d'
WIDTHS = (32, 42, 48)   # 58 mm, 80 mm fuente B ajustada, 80 mm fuente A


class Unreachable(OSError):
    """No se pudo abrir la conexión: nada se envió. Reintentar es seguro."""


class Uncertain(OSError):
    """La conexión se abrió y el envío falló o se interrumpió: puede haberse impreso."""


def check_host(host):
    """IP literal privada o loopback; rechaza públicas, enlace local y multicast."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError as exc:
        raise ValueError('Indica la IP de la impresora (por ejemplo 192.168.1.50)') from exc
    if address.is_link_local or address.is_multicast or address.is_unspecified or address.is_reserved:
        raise ValueError('Dirección de impresora no permitida')
    if not (address.is_private or address.is_loopback):
        raise ValueError('Solo se admiten impresoras de la red local')
    return str(address)


def money(cents):
    return ('%.2f' % (cents / 100)).replace('.', ',') + ' EUR'


def two_columns(left, right, width):
    space = width - len(right) - 1
    if len(left) > space:
        left = left[:max(space, 1)]
    return left + ' ' * (width - len(left) - len(right)) + right


def wrap(text, width):
    words, line, out = str(text).split(), '', []
    for word in words:
        while len(word) > width:
            out.append(word[:width]); word = word[width:]
        if len(line) + len(word) + (1 if line else 0) > width:
            out.append(line); line = word
        else:
            line = (line + ' ' + word) if line else word
    if line:
        out.append(line)
    return out or ['']


def bill_text(data, width, simulation):
    """Pre-cuenta: no es factura ni ticket fiscal."""
    sep = '-' * width
    lines = ['@@EL GUITI', '@@PRE-CUENTA', sep,
             two_columns('Mesa %s' % data['table'], time.strftime('%d/%m/%Y %H:%M', time.localtime(data['now'])), width),
             'Atiende: %s' % data['actor'], sep]
    for item in data['items']:
        label = '%d x %s' % (item['qty'], item['name'])
        first, *rest = wrap(label, width - 12)
        lines.append(two_columns(first, money(item['total_cents']), width))
        lines.extend('    ' + r for r in rest)
        for extra in item['extras']:
            lines.append('    + ' + extra)
        if item['qty'] > 1:
            lines.append('    (%s/ud)' % money(item['unit_cents']))
    lines += [sep, '@@' + two_columns('TOTAL', money(data['charged_cents']), width)]
    if data['paid_cents']:
        lines += [two_columns('Pagado', money(data['paid_cents']), width),
                  two_columns('PENDIENTE', money(data['balance_cents']), width)]
    lines += [sep, 'Documento no valido como factura.', 'Solicite su factura simplificada.']
    if simulation:
        lines.append('SIMULACION - importes de prueba')
    return '\n'.join(lines)


def chit_text(data, width):
    """Comanda de preparación para una estación."""
    sep = '=' * width
    lines = ['@@%s' % data['station'].upper(), '@@MESA %s' % data['table'],
             two_columns('Comanda #%d' % data['command_id'], time.strftime('%H:%M', time.localtime(data['now'])), width), sep]
    for item in data['items']:
        lines.extend('@@' + part for part in wrap('%d x %s' % (item['qty'], item['name']), width // 2))
        if item['note']:
            lines.extend('   >> ' + part for part in wrap(item['note'], width - 6))
    lines.append(sep)
    return '\n'.join(lines)


def escpos(text):
    """Texto -> ESC/POS. '@@' = negrita y doble tamaño; '@@@' = triple tamaño (número de mesa)."""
    out = bytearray(ESC + b'@' + ESC + b't\x13')        # inicializar, página de códigos CP858 (€, acentos)
    for line in text.split('\n'):
        big = line.startswith('@@')
        if big:
            size = b'\x22' if line.startswith('@@@') else b'\x11'
            out += ESC + b'E\x01' + GS + b'!' + size
            line = line[3:] if line.startswith('@@@') else line[2:]
        out += line.encode('cp858', errors='replace') + b'\n'
        if big:
            out += ESC + b'E\x00' + GS + b'!\x00'
    out += b'\n\n\n' + GS + b'V\x42\x00'                 # avanzar y cortar
    return bytes(out)


def plain(text):
    return '\n'.join(line[3:] if line.startswith('@@@') else line[2:] if line.startswith('@@') else line for line in text.split('\n'))


def command_text(data, width):
    """Comanda de barra/cocina: mesa muy grande (o PEDIDO PARA LLEVAR), zona o cliente, nº, horas."""
    sep = '=' * width
    clock = lambda t: time.strftime('%H:%M', time.localtime(t))
    take = data.get('takeaway')
    lines = []
    if take:
        lines += ['@@@' + part for part in wrap('PEDIDO PARA LLEVAR', width // 3)]
        lines += ['@@' + part for part in wrap(take['customer_name'], width // 2)]
        lines += ['@@RECOGIDA %s  %s' % (clock(take['pickup_at']), time.strftime('%d/%m', time.localtime(take['pickup_at']))), 'Pedido %s' % take['code']]
        if take.get('activated_late'):
            lines.append('@@!! URGENTE: ACTIVADO TARDE !!')
    else:
        lines += ['@@@MESA %s' % data['table']]
        if data.get('zone'):
            lines.append('@@' + data['zone'])
    lines.append(two_columns('Comanda #%d  %s' % (data['command_id'], data['station'].upper() + (' - ' + data['destination'].upper() if data.get('destination') else '')),
                             'Enviada %s' % clock(data['now']), width))
    lines.append(sep)
    for item in data['items']:
        lines.extend('@@' + part for part in wrap('%d x %s' % (item['qty'], item['name']), width // 2))
        if item['note']:
            lines.extend('   >> ' + part for part in wrap(item['note'], width - 6))
    lines.append(sep)
    return '\n'.join(lines)


def notice_text(data, width):
    sep = '=' * width
    return '\n'.join(['@@@' + data['headline'][:width // 3], '@@' + data['customer_name'], 'Pedido %s' % data['code'], sep,
                       time.strftime('%H:%M', time.localtime(data['now'])), 'No preparar / retirar si ya estaba en marcha.', sep])


def deliver(printer, job_id, text, folder):
    """Envía un trabajo. Unreachable: nada enviado (reintento seguro). Uncertain: puede haberse impreso."""
    if printer['kind'] == 'virtual':
        mode = printer.get('simulate') or 'ok'
        if mode == 'refuse':
            raise Unreachable('simulada: conexión rechazada')
        if mode == 'drop_after_send':
            raise Uncertain('simulada: corte tras recibir el ticket')
        folder = Path(folder)
        folder.mkdir(exist_ok=True)
        (folder / ('ticket-%05d.txt' % job_id)).write_text(plain(text), encoding='utf-8')
        return
    host = check_host(printer['host'])
    try:
        connection = socket.create_connection((host, printer['port']), timeout=3)
    except OSError as exc:
        raise Unreachable(str(exc)) from exc
    try:
        with connection:
            connection.settimeout(5)
            connection.sendall(escpos(text))
    except OSError as exc:
        raise Uncertain(str(exc)) from exc
