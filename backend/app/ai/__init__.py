# Built by Yassine Sinif - AI & Data Engineer Intern - Aptiv, Tangier
# Development period: 1 July 2026 - 21 August 2026

"""AI assistant + weekly report module.

Design principle (non-negotiable): the LLM NEVER computes or invents a number.
It is an orchestrator — it decides which platform tools to call; every figure,
chart and case it presents comes from a tool result computed by the same query
code the dashboard uses. If the LLM is unreachable, everything data-side still
works (reports generate without narrative, the assistant reports "unavailable").
"""
