import io
import json
import logging
import time
import threading
from collections import deque
from datetime import datetime

from odoo import models, fields

_logger = logging.getLogger(__name__)

# ── Global state ────────────────────────────────────────────────────────
_buffers = {}           # {uid: deque(maxlen=BUFFER_SIZE)}
_active = {}            # {uid: last_heartbeat_time}
_lock = threading.Lock()
_has_active = False     # fast boolean flag — avoids lock check on every query

_original_execute = None
_patched = False
_patch_lock = threading.Lock()
_original_print = print

BUFFER_SIZE = 2000
SESSION_TIMEOUT = 35    # seconds — slightly longer than poll interval


def _refresh_flag():
    """Update the fast boolean flag after any change to _active."""
    global _has_active
    _has_active = bool(_active)


def _cleanup():
    """Remove expired sessions."""
    cutoff = time.time() - SESSION_TIMEOUT
    expired = [u for u, t in _active.items() if t < cutoff]
    for u in expired:
        del _active[u]
        _buffers.pop(u, None)
    _refresh_flag()


def register_uid(uid):
    with _lock:
        _active[uid] = time.time()
        if uid not in _buffers:
            _buffers[uid] = deque(maxlen=BUFFER_SIZE)
        _refresh_flag()
    _ensure_patched()


def heartbeat_uid(uid):
    with _lock:
        if uid in _active:
            _active[uid] = time.time()


def unregister_uid(uid):
    with _lock:
        _active.pop(uid, None)
        _buffers.pop(uid, None)
        _refresh_flag()


def drain_logs(uid):
    """Return and clear all buffered logs for uid."""
    with _lock:
        buf = _buffers.get(uid)
        if not buf:
            return []
        items = list(buf)
        buf.clear()
        return items


def _append_log(log_type, message, detail, duration_ms):
    """Append to all active buffers. Just a deque.append — nanoseconds."""
    entry = {
        'type': log_type,
        'message': message[:1500],
        'detail': detail[:3000] if detail else '',
        'duration': round(duration_ms, 2),
        'ts': datetime.now().strftime('%H:%M:%S.%f')[:-3],
    }
    # Lock is brief — just iterating a small dict and calling deque.append
    with _lock:
        for buf in _buffers.values():
            buf.append(entry)


# ── Monkey patches ─────────────────────────────────────────────────────
def _ensure_patched():
    global _patched, _original_execute

    with _patch_lock:
        if _patched:
            return

        from odoo.sql_db import Cursor
        _original_execute = Cursor.execute

        def _wrapped_execute(self, query, params=None, log_exceptions=None):
            # ★ Fast exit — single boolean check, no lock, no function call
            if not _has_active:
                return _original_execute(self, query, params, log_exceptions)

            t0 = time.perf_counter()
            try:
                res = _original_execute(self, query, params, log_exceptions)
            except Exception as exc:
                ms = (time.perf_counter() - t0) * 1000
                _append_log('error', f'SQL Error: {str(exc)[:300]}',
                            _sql_str(query, params), ms)
                raise

            ms = (time.perf_counter() - t0) * 1000
            qs = query if isinstance(query, str) else str(query)

            # Skip internal noise
            if ('bus_bus' in qs or 'dev_console' in qs
                    or 'base_registry_signaling' in qs
                    or 'ir_cron' in qs
                    or 'base_cache_signaling' in qs):
                return res

            _append_log('sql', _sql_summary(qs), _sql_str(query, params), ms)
            return res

        Cursor.execute = _wrapped_execute

        # ── print() patch ──────────────────────────────────────────
        import builtins

        def _wrapped_print(*a, **kw):
            _original_print(*a, **kw)
            if not _has_active:
                return
            buf = io.StringIO()
            _original_print(*a, file=buf, **kw)
            msg = buf.getvalue().rstrip('\n')
            if msg and 'dev_console' not in msg:
                _append_log('print', msg, '', 0)

        builtins.print = _wrapped_print

        # ── Logger handler — captures everything the terminal shows ──
        handler = _DevConsoleHandler()
        handler.setFormatter(logging.Formatter(
            '%(name)s: %(message)s'
        ))
        root = logging.getLogger()
        handler.setLevel(root.level or logging.INFO)
        root.addHandler(handler)

        _patched = True
        _logger.info('tbip_dev_console: patches activated')


def _sql_summary(q):
    line = q.strip().split('\n')[0].strip()
    return (line[:150] + '…') if len(line) > 150 else line


def _sql_str(query, params):
    q = query if isinstance(query, str) else str(query)
    q = q.strip()
    if not params:
        return q
    try:
        if isinstance(params, dict):
            p = {k: str(v)[:80] for k, v in params.items()}
        else:
            p = [str(x)[:80] for x in params]
        return f"{q}\n\n-- Params: {json.dumps(p)}"
    except Exception:
        return q


# ── Log handler — captures all Python logger output ───────────────────
_LOG_TYPE_MAP = {
    logging.DEBUG: 'debug',
    logging.INFO: 'info',
    logging.WARNING: 'warning',
    logging.ERROR: 'error',
    logging.CRITICAL: 'error',
}


class _DevConsoleHandler(logging.Handler):
    """Logging handler that pushes records into the dev console buffers."""

    def emit(self, record):
        if not _has_active:
            return
        # Skip our own logs to avoid feedback loop
        if 'dev_console' in (record.name or ''):
            return
        try:
            msg = self.format(record)
            log_type = _LOG_TYPE_MAP.get(record.levelno, 'info')
            _append_log(log_type, msg, '', 0)
        except Exception:
            pass


# ── Transient model for ACL ────────────────────────────────────────────
class DevConsoleLog(models.TransientModel):
    _name = 'dev.console.log'
    _description = 'Dev Console Log'
    name = fields.Char()
