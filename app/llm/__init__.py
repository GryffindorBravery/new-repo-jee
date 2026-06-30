"""Groq LLM integration with rate-limit awareness and template fallback.

Design:
  - LLM is called ONCE per /predict request (batched for all Section B entries)
  - Rate limiter tracks RPM/TPM/RPD against free-tier limits
  - On rate-limit / API failure / no API key: falls back to templated text
  - LRU cache avoids duplicate calls for the same session+profile
"""
