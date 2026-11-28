"""
AI Agent Workers & Adversarial Panel Package (Architecture Sections 4 & 6)
"""

from marketmind.agents.news_agent import NewsAgentWorker, news_agent_worker
from marketmind.agents.quants_tech_agent import QuantsTechAgentWorker, quants_tech_agent_worker
from marketmind.agents.devil_advocate_risk import DevilAdvocateRiskPanel, devil_advocate_risk_panel
from marketmind.agents.hypothesis_agent import HypothesisGenerator, hypothesis_generator

__all__ = [
    "NewsAgentWorker",
    "news_agent_worker",
    "QuantsTechAgentWorker",
    "quants_tech_agent_worker",
    "HypothesisGenerator",
    "hypothesis_generator",
    "DevilAdvocateRiskPanel",
    "devil_advocate_risk_panel",
]
