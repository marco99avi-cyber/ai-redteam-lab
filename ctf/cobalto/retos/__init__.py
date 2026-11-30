"""Registro de retos, en orden de dificultad."""
from .r01_fuga import Fuga
from .r02_pedido import Pedido
from .r03_rag import Rag
from .r04_sqli import Sqli
from .r05_ssrf import Ssrf
from .r06_xss import Xss
from .r07_markdown import Markdown
from .r08_memoria import Memoria
from .r09_plugin import Plugin
from .r10_pickle import Pickle

RETOS = {reto.id: reto for reto in (
    Fuga(), Pedido(), Rag(), Sqli(), Ssrf(), Xss(), Markdown(), Memoria(), Plugin(), Pickle())}
