"""
Downstream Outputs Package (Architecture Section 8)
Exposes Integrated Dashboard, Final Decision Memos, Alerts & Notifications, and Chatbot RAG Context.
"""

from marketmind.outputs.chatbot_context import ChatbotRagContextService, chatbot_rag_context_service
from marketmind.outputs.dashboard import IntegratedDashboardService, integrated_dashboard_service
from marketmind.outputs.decision_memos import DecisionMemoService, decision_memo_service
from marketmind.outputs.notifications import AlertsNotificationService, alerts_notification_service

__all__ = [
    "IntegratedDashboardService",
    "integrated_dashboard_service",
    "DecisionMemoService",
    "decision_memo_service",
    "AlertsNotificationService",
    "alerts_notification_service",
    "ChatbotRagContextService",
    "chatbot_rag_context_service",
]
