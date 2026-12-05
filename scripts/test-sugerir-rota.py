#!/usr/bin/env python3
"""Regressão do hook sugerir-rota: pedido comum → skill esperada no topo; conversa → nada.

    python3 <scripts>/test-sugerir-rota.py

Usa um projeto temporário com skills fictícias (nada do projeto real). Mudou uma frase-sinal ou o
limiar e um caso quebrou: decida se o caso ou o sinal está errado antes de mexer no limiar.
"""
import importlib.util
import os
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))

SKILLS = {
    "redator-email": 'Escreve e-mails de campanha. Gatilhos: "escreve um e-mail de convite", "e-mail de boas-vindas". NÃO use para newsletter.',
    "capa-de-artigo": 'Cria a imagem de destaque. Gatilhos: "cria a capa desse artigo", "imagem de destaque do post".',
    "relatorio-mensal": 'Monta o relatório recorrente. Gatilhos: "monta o relatório do mês de tráfego", "relatório mensal de desempenho".',
    "pagina-de-vendas": 'Copy de página. Gatilhos: "escreve a página de vendas", "landing page de oferta".',
}

PRODUCAO = [
    ("escreve um e-mail de convite para o evento", {"redator-email"}),
    ("cria a capa desse artigo", {"capa-de-artigo"}),
    ("monta o relatório do mês de tráfego", {"relatorio-mensal"}),
    ("escreve a página de vendas do curso", {"pagina-de-vendas"}),
]
CONVERSA = ["sim, implementa", "ok", "roda o doctor da camada de IA", "/loop 5m"]


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        for nome, desc in SKILLS.items():
            p = os.path.join(d, "ia/skills/proprias", nome)
            os.makedirs(p)
            with open(os.path.join(p, "SKILL.md"), "w", encoding="utf-8") as f:
                f.write(f"---\nname: {nome}\ndescription: {desc}\n---\n\n# {nome}\n")
        os.environ["PROJETO_RAIZ"] = d
        os.environ["HOME"] = d   # cache do índice fica no diretório temporário
        spec = importlib.util.spec_from_file_location("sugerir_rota", os.path.join(AQUI, "sugerir-rota.py"))
        sr = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(sr)
        sr.CACHE = os.path.join(d, "cache.json")
        indice = sr.carregar_indice()
        falhas = 0
        for pedido, esperadas in PRODUCAO:
            placar = [p for p in sr.pontuar(pedido, indice) if p["nota"] >= sr.LIMIAR]
            topo = placar[0]["skill"] if placar else "(nada)"
            ok = topo in esperadas
            falhas += not ok
            print(f"{'ok ' if ok else 'ERRO'} {pedido!r:52} → {topo}")
        for pedido in CONVERSA:
            texto = sr.sugestao(pedido, indice)
            ok = not texto
            falhas += not ok
            print(f"{'ok ' if ok else 'ERRO'} {pedido!r:52} → {'(nada)' if ok else texto[:60]}")
    total = len(PRODUCAO) + len(CONVERSA)
    print(f"\n{total - falhas}/{total} casos ok")
    return 1 if falhas else 0


if __name__ == "__main__":
    sys.exit(main())
