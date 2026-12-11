import logging
import sys
import time
import threading
import io
import json
import traceback
from datetime import datetime, timedelta

from odoo import models, fields, api, SUPERUSER_ID
from odoo.tools import sql

_logger = logging.getLogger(__name__)

# Global state for tracking active console sessions
_active_sessions = {}  # {user_id: timestamp}
_active_sessions_lock = threading.Lock()

# Original cursor execute reference
_original_execute = None
_patched = False
_patch_lock = threading.Lock()

# Store for captured prints per thread
_print_buffer = threading.local()

# Original print function
_original_print = print


def _get_active_user_ids():
    """Get user IDs with active console sessions (within last 60s)."""
    cutoff = time.time() - 60
    with _active_sessions_lock:
        expired = [uid for uid, ts in _active_sessions.items() if ts < cutoff]
        for uid in expired:
            del _active_sessions[uid]
        return set(_active_sessions.keys())


class DevConsoleLog(models.TransientModel):
    """Transient model to hold console log entries (not persisted long-term)."""
    _name = 'dev.console.log'
    _description = 'Developer Console Log Entry'

    log_type = fields.Selection([
        ('sql', 'SQL Query'),
        ('rpc', 'RPC Call'),
        ('print', 'Print'),
        ('error', 'Error'),
        ('info', 'Info'),
    ], string='Type')
    message = fields.Text('Message')
    detail = fields.Text('Detail')
    duration = fields.Float('Duration (ms)')
    timestamp = fields.Datetime('Timestamp', default=fields.Datetime.now)
    user_id = fields.Many2one('res.users', string='User')


class DevConsoleMixin(models.AbstractModel):
    _name = 'dev.console.mixin'
    _description = 'Developer Console Mixin'

    @api.model
    def register_session(self):
        """Register the current user as having an active console session."""
        uid = self.env.uid
        with _active_sessions_lock:
            _active_sessions[uid] = time.time()
        _ensure_patched()
        return {'status': 'ok', 'user_id': uid}

    @api.model
    def unregister_session(self):
        """Unregister the current user's console session."""
        uid = self.env.uid
        with _active_sessions_lock:
            _active_sessions.pop(uid, None)
        return {'status': 'ok'}

    @api.model
    def heartbeat(self):
        """Heartbeat to keep session alive."""
        uid = self.env.uid
        with _active_sessions_lock:
            _active_sessions[uid] = time.time()
        return {'status': 'ok'}

    @api.model
    def send_log(self, log_type, message, detail='', duration=0, target_user_id=None):
        """Send a log entry to the bus for specific users."""
        user_ids = [target_user_id] if target_user_id else list(_get_active_user_ids())
        if not user_ids:
            return

        payload = {
            'type': log_type,
            'message': str(message)[:2000],
            'detail': str(detail)[:5000] if detail else '',
            'duration': round(duration, 3),
            'timestamp': fields.Datetime.now().isoformat(),
        }

        for uid in user_ids:
            try:
                partner = self.env['res.users'].browse(uid).partner_id
                self.env['bus.bus']._sendone(partner, 'dev_console/log', payload)
            except Exception:
                pass


def _ensure_patched():
    """Monkey-patch cursor.execute and print to capture SQL and prints."""
    global _patched, _original_execute, _original_print

    with _patch_lock:
        if _patched:
            return

        # Patch SQL cursor execute
        from odoo.sql_db import Cursor
        _original_execute = Cursor.execute

        def _patched_execute(self, query, params=None, log_exceptions=None):
            active_users = _get_active_user_ids()
            if not active_users:
                return _original_execute(self, query, params, log_exceptions)

            start = time.time()
            try:
                result = _original_execute(self, query, params, log_exceptions)
            except Exception as e:
                duration_ms = (time.time() - start) * 1000
                # Send error log
                _send_bus_log_raw(
                    'error',
                    f'SQL Error: {str(e)[:500]}',
                    _format_sql(query, params),
                    duration_ms,
                    active_users,
                )
                raise
            else:
                duration_ms = (time.time() - start) * 1000
                # Only log queries that take meaningful time or are not internal bus queries
                query_str = query if isinstance(query, str) else query.decode('utf-8', errors='replace') if isinstance(query, bytes) else str(query)
                # Skip bus_bus polling queries and very fast internal queries
                if 'bus_bus' not in query_str and 'dev_console' not in query_str:
                    _send_bus_log_raw(
                        'sql',
                        _format_sql_summary(query_str),
                        _format_sql(query, params),
                        duration_ms,
                        active_users,
                    )
                return result

        Cursor.execute = _patched_execute

        # Patch print
        def _patched_print(*args, **kwargs):
            _original_print(*args, **kwargs)
            active_users = _get_active_user_ids()
            if active_users:
                output = io.StringIO()
                _original_print(*args, file=output, **kwargs)
                msg = output.getvalue().rstrip('\n')
                if msg and 'dev_console' not in msg:
                    _send_bus_log_raw('print', msg, '', 0, active_users)

        import builtins
        builtins.print = _patched_print

        _patched = True
        _logger.info("Developer Console: SQL and print() patching activated")


def _send_bus_log_raw(log_type, message, detail, duration, user_ids):
    """Send log directly via SQL to avoid recursion."""
    try:
        from odoo.modules.registry import Registry
        import odoo

        db_name = getattr(threading.current_thread(), 'dbname', None)
        if not db_name:
            return

        payload = {
            'type': log_type,
            'message': str(message)[:2000],
            'detail': str(detail)[:5000] if detail else '',
            'duration': round(duration, 3),
            'timestamp': datetime.now().isoformat(),
        }

        registry = Registry(db_name)
        with registry.cursor() as cr:
            for uid in user_ids:
                try:
                    cr.execute(
                        "SELECT partner_id FROM res_users WHERE id = %s",
                        (uid,)
                    )
                    row = cr.fetchone()
                    if not row:
                        continue
                    partner_id = row[0]

                    # Odoo 18 bus_bus format
                    channel = json.dumps(["res.partner", partner_id])
                    message_payload = json.dumps({
                        'type': 'dev_console/log',
                        'payload': payload,
                    })

                    _original_execute(cr,
                        """
                        INSERT INTO bus_bus (channel, message, create_date, write_date, create_uid, write_uid)
                        VALUES (%s, %s, NOW() AT TIME ZONE 'UTC', NOW() AT TIME ZONE 'UTC', %s, %s)
                        """,
                        (channel, message_payload, SUPERUSER_ID, SUPERUSER_ID),
                    )
                except Exception:
                    pass
    except Exception:
        pass


def _format_sql(query, params=None):
    """Format SQL query for display."""
    if isinstance(query, bytes):
        query = query.decode('utf-8', errors='replace')
    query = str(query).strip()
    if params:
        try:
            if isinstance(params, dict):
                detail = f"{query}\n\n-- Params: {json.dumps({k: str(v)[:100] for k, v in params.items()})}"
            else:
                detail = f"{query}\n\n-- Params: {json.dumps([str(p)[:100] for p in params])}"
        except (TypeError, ValueError):
            detail = f"{query}\n\n-- Params: {str(params)[:500]}"
    else:
        detail = query
    return detail


def _format_sql_summary(query_str):
    """Create a short summary of the SQL query."""
    query_str = query_str.strip()
    # Get first line or first 120 chars
    first_line = query_str.split('\n')[0].strip()
    if len(first_line) > 120:
        first_line = first_line[:120] + '...'
    return first_line
