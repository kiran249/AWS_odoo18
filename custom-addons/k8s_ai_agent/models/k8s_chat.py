from markupsafe import Markup, escape

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from .k8s_client import K8sError


class K8sAgentChat(models.Model):
    _name = "k8s.agent.chat"
    _description = "Kubernetes AI Agent Conversation"
    _order = "write_date desc"

    name = fields.Char(default=lambda self: _("New conversation"))
    cluster_id = fields.Many2one("k8s.cluster", required=True, ondelete="cascade")
    user_id = fields.Many2one("res.users", default=lambda self: self.env.user, readonly=True)
    message_ids = fields.One2many("k8s.agent.chat.message", "chat_id")
    pending_message = fields.Text("Your question")
    conversation_html = fields.Html(compute="_compute_conversation_html", sanitize=True)

    @api.depends("message_ids.content", "message_ids.role")
    def _compute_conversation_html(self):
        for chat in self:
            parts = []
            for m in chat.message_ids.sorted("id"):
                who = _("You") if m.role == "user" else _("KubeDoctor")
                bg = "#e8f0fe" if m.role == "user" else "#f3f6f4"
                body = escape(m.content or "").replace("\n", Markup("<br/>"))
                parts.append(Markup(
                    '<div style="margin:6px 0;padding:8px 12px;border-radius:8px;background:%s">'
                    '<b>%s</b><br/>%s</div>') % (bg, who, body))
                if m.transcript:
                    parts.append(Markup(
                        '<details style="margin:0 0 8px 12px"><summary>%s</summary>'
                        '<pre style="white-space:pre-wrap;font-size:11px">%s</pre></details>') % (
                        _("Investigation steps"), m.transcript))
            chat.conversation_html = Markup("").join(parts) or Markup(
                "<p><i>%s</i></p>") % _("Ask anything: 'Why is the payments pod crashing?', "
                                        "'Which nodes are under pressure?', 'Check StatefulSet redis'.")

    def action_send(self):
        for chat in self:
            q = (chat.pending_message or "").strip()
            if not q:
                continue
            history = [(m.role, m.content) for m in chat.message_ids.sorted("id")[-12:]]
            self.env["k8s.agent.chat.message"].create({"chat_id": chat.id, "role": "user", "content": q})
            if chat.name == _("New conversation"):
                chat.name = q[:60]
            try:
                res = self.env["k8s.ai.agent"]._chat(chat.cluster_id, history, q)
            except (K8sError, UserError) as e:
                res = {"text": _("⚠️ %s", e), "transcript": ""}
            text = res.get("text") or ""
            diag = res.get("diagnosis")
            if diag:
                text = "%s\n\nRoot cause: %s\n\nFix: %s" % (
                    diag.get("summary", ""), diag.get("root_cause", ""), diag.get("recommendation", ""))
            self.env["k8s.agent.chat.message"].create({
                "chat_id": chat.id, "role": "assistant", "content": text or _("(no answer)"),
                "transcript": res.get("transcript")})
            chat.pending_message = False
        return True


class K8sAgentChatMessage(models.Model):
    _name = "k8s.agent.chat.message"
    _description = "Kubernetes AI Agent Message"
    _order = "id"

    chat_id = fields.Many2one("k8s.agent.chat", required=True, ondelete="cascade", index=True)
    role = fields.Selection([("user", "User"), ("assistant", "Assistant")], required=True)
    content = fields.Text()
    transcript = fields.Text()
