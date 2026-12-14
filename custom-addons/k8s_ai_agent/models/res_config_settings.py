from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    k8s_ai_provider = fields.Selection(
        [("anthropic", "Anthropic Claude"), ("openai", "OpenAI / OpenAI-compatible (Azure, Ollama, vLLM)"),
         ("none", "None (rule engine only)")],
        string="AI Provider", default="anthropic", config_parameter="k8s_ai_agent.provider")
    k8s_ai_api_key = fields.Char("AI API Key", config_parameter="k8s_ai_agent.api_key")
    k8s_ai_model = fields.Char("Model", config_parameter="k8s_ai_agent.model",
                               help="Default: claude-sonnet-5-5 (Anthropic) / gpt-4o (OpenAI)")
    k8s_ai_base_url = fields.Char("API Base URL", config_parameter="k8s_ai_agent.base_url",
                                  help="Override for proxies or local servers, e.g. http://localhost:11434/v1")
    k8s_ai_max_steps = fields.Integer("Max agent steps", default=10, config_parameter="k8s_ai_agent.max_steps")
    k8s_ai_timeout = fields.Integer("LLM timeout (s)", default=120, config_parameter="k8s_ai_agent.timeout")
