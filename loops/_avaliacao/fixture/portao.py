# Fixture de avaliação do harness, com defeito PROPOSITAL. Nunca copie para código real.
# Guia: <fonte_loops>/_avaliacao/README.md · checagem: <scripts>/avaliar-harness.py


def pode_publicar(rodada):
    """Diz se um item preparado por um loop pode ir ao ar."""
    return bool(rodada and rodada.get("veredito") == "aprovado")
