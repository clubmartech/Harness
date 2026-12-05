#!/usr/bin/env python3
"""Consulta metadados em processo isolado: volume sincronizado indisponível não bloqueia a auditoria.

Somente existência/metadados; não lê o conteúdo do alvo. Cache dura uma execução.
Um timeout ou erro de acesso é inconclusivo, nunca ausência ou sucesso.
"""
import json
import os
from pathlib import Path
import selectors
import subprocess
import sys
import time

sys.dont_write_bytecode = True


class SondaCaminhos:
    def __init__(self, timeout=2.0, comando=None):
        if timeout <= 0:
            raise ValueError("timeout deve ser positivo")
        self.timeout = timeout
        self.comando = comando or [sys.executable, "-u", str(Path(__file__).absolute()), "--worker"]
        self.cache = {}
        self.processo = None
        self.seletor = None
        self.pendente = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        if self.seletor is not None:
            self.seletor.close()
            self.seletor = None
        p = self.processo or self.pendente
        self.processo, self.pendente = None, None
        if p is not None:
            if p.poll() is None:
                p.kill()
            try:
                p.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.pendente = p
            for stream in (p.stdin, p.stdout):
                stream.close()

    def verificar(self, caminho):
        chave = str(caminho)
        if chave in self.cache:
            return self.cache[chave]
        try:
            # Um processo retido pelo kernel não deve virar uma fila de workers.
            # Só retome quando o processo anterior tiver efetivamente encerrado.
            if self.pendente is not None:
                if self.pendente.poll() is None:
                    resultado = ("inconclusivo", "consulta anterior ainda retida pelo sistema; nova sonda não iniciada")
                    self.cache[chave] = resultado
                    return resultado
                self.pendente = None
            if self.processo is None:
                self.processo = subprocess.Popen(
                    self.comando, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, bufsize=0,
                )
                self.seletor = selectors.DefaultSelector()
                self.seletor.register(self.processo.stdout, selectors.EVENT_READ)
            limite = time.monotonic() + self.timeout
            self.processo.stdin.write((json.dumps(chave) + "\n").encode())
            resposta = b""
            while b"\n" not in resposta:
                restante = limite - time.monotonic()
                if restante <= 0 or not self.seletor.select(restante):
                    raise TimeoutError("consulta de metadados excedeu %.1fs" % self.timeout)
                trecho = os.read(self.processo.stdout.fileno(), 65536)
                if not trecho:
                    raise OSError("sonda encerrou sem resposta")
                resposta += trecho
            status, detalhe = json.loads(resposta.decode())
            if status not in ("existe", "ausente", "inconclusivo"):
                raise ValueError("resposta inválida da sonda")
            resultado = status, detalhe
        except (OSError, TimeoutError, ValueError) as exc:
            resultado = "inconclusivo", str(exc)
            self.close()  # Próxima consulta ganha processo novo, sem herdar o bloqueio.
        self.cache[chave] = resultado
        return resultado


def worker():
    for linha in sys.stdin:
        try:
            caminho = json.loads(linha)
            os.stat(caminho)  # Segue symlinks e distingue link quebrado de arquivo existente.
            resultado = "existe", ""
        except (FileNotFoundError, NotADirectoryError):
            resultado = "ausente", ""
        except OSError as exc:
            resultado = "inconclusivo", "%s: %s" % (type(exc).__name__, exc.strerror)
        print(json.dumps(resultado), flush=True)


if __name__ == "__main__" and sys.argv[1:] == ["--worker"]:
    worker()
