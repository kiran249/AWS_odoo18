{
    "name": "Kubernetes AI Agent",
    "version": "18.0.1.0.0",
    "summary": "AI agent that monitors Kubernetes Pods, Nodes, DaemonSets and "
               "StatefulSets, diagnoses failures and remediates them.",
    "description": """
Kubernetes AI Agent for Odoo 18
===============================
* Connect one or more Kubernetes clusters (bearer token or kubeconfig).
* Periodic inventory sync of Nodes, Pods, DaemonSets, StatefulSets,
  Deployments, PVCs and Warning events.
* Rule engine that detects 25+ failure types (CrashLoopBackOff,
  ImagePullBackOff, OOMKilled, Unschedulable, NodeNotReady, Disk/Memory/PID
  pressure, stuck Terminating, Evicted, DaemonSet gaps, StatefulSet degraded or
  stuck rollouts, Pending PVCs, failed probes ...).
* LLM agent (Anthropic Claude or any OpenAI-compatible API) that inspects
  logs, events and specs with tools, finds the root cause and proposes fixes.
* Remediation engine with risk levels, human approval, dry-run, protected
  namespaces and optional auto-remediation for low-risk fixes.
* Chat with the agent about any cluster.
""",
    "author": "Custom",
    "license": "LGPL-3",
    "category": "Productivity/DevOps",
    "depends": ["base", "mail"],
    "external_dependencies": {"python": ["requests", "pyyaml"]},
    "data": [
        "security/security.xml",
        "security/ir.model.access.csv",
        "data/ir_cron.xml",
        "views/k8s_cluster_views.xml",
        "views/k8s_resource_views.xml",
        "views/k8s_issue_views.xml",
        "views/k8s_action_views.xml",
        "views/k8s_chat_views.xml",
        "views/res_config_settings_views.xml",
        "views/menus.xml",
    ],
    "application": True,
    "installable": True,
}
