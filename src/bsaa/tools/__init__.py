"""Herramientas de BSAA.

Por ahora solo `consultar_protocolo`: búsqueda de lectura en ChromaDB. El agente decide
cuándo llamarla, con qué palabras y si necesita buscar otra vez; el handler no llama a
ningún LLM ni genera la respuesta final.
"""

from bsaa.tools.protocolos import consultar_protocolo, consultar_protocolo_tool

__all__ = ["consultar_protocolo", "consultar_protocolo_tool"]
