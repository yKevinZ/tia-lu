"""Tia Lu - criador de atividades escolares.

A tela e feita em HTML/CSS (tia_lu.html) e roda dentro de uma janela de programa.
O PDF e gerado pelo proprio Microsoft Edge (ou Google Chrome) do computador,
entao a folha sai exatamente como aparece na previa.

Os dados ficam em: Documentos/Tia Lu
"""
import base64
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import urllib.request
import uuid
from pathlib import Path

import webview
from PIL import Image

NOME_APP = "Tia Lu"

# Endereco do site onde ficam os icones (troque pelo endereco real, terminando com /icones/)
ICONES_URL = "https://raw.githubusercontent.com/yKevinZ/tia-lu/main/icones/"
ICONES = ["bomb.png", "trash.png", "moon.png", "sun.png", "eye.png", "save.png", "image-down.png", "icon.ico"]

DOCS = Path.home() / "Documents"
PASTA = DOCS / "Tia Lu"
PASTA_IMG = PASTA / "imagens"
PASTA_ICONES = PASTA / "icones"
ARQUIVO = PASTA / "projetos.json"

try:  # aproveita os projetos da versao anterior, se existirem
    antiga = DOCS / "Criador de Atividades"
    if antiga.exists() and not PASTA.exists():
        shutil.copytree(antiga, PASTA)
except Exception:
    pass


# ---------------------------------------------------------------- utilitarios
def recurso(nome):
    """Caminho de um arquivo que acompanha o programa (funciona tambem dentro do .exe)."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base / nome)


def abrir_arquivo(caminho):
    if sys.platform.startswith("win"):
        os.startfile(caminho)
    elif sys.platform == "darwin":
        subprocess.run(["open", caminho])
    else:
        subprocess.run(["xdg-open", caminho])


def importar_imagem(origem):
    """Copia a imagem para a pasta do programa e devolve o nome do arquivo copiado."""
    PASTA_IMG.mkdir(parents=True, exist_ok=True)
    nome = uuid.uuid4().hex + Path(origem).suffix.lower()
    shutil.copy2(origem, PASTA_IMG / nome)
    return nome


# --------------------------------------------------------------------- icones
def icones_faltando():
    return [n for n in ICONES if not (PASTA_ICONES / n).exists()]


def baixar_icones():
    """Baixa os icones que ainda nao existem localmente. Depois disso, so usa os arquivos locais."""
    faltam = icones_faltando()
    if not faltam or "SEU-SITE" in ICONES_URL:
        return
    PASTA_ICONES.mkdir(parents=True, exist_ok=True)
    for nome in faltam:
        try:
            with urllib.request.urlopen(ICONES_URL.rstrip("/") + "/" + nome, timeout=15) as r:
                dados = r.read()
            parcial = PASTA_ICONES / (nome + ".part")
            parcial.write_bytes(dados)
            parcial.replace(PASTA_ICONES / nome)
        except Exception:
            pass


# ---------------------------------------------------------------------- fontes
def _ler_name(d):
    _, n, so = struct.unpack(">HHH", d[:6])
    fam1 = fam16 = None
    for i in range(n):
        pid, _eid, _lid, nid, ln, off = struct.unpack(">6H", d[6 + i * 12:18 + i * 12])
        if nid not in (1, 16):
            continue
        bruto = d[so + off:so + off + ln]
        try:
            s = bruto.decode("utf-16-be") if pid in (0, 3) else bruto.decode("mac_roman")
        except Exception:
            continue
        s = s.strip()
        if not s:
            continue
        if nid == 16 and (fam16 is None or pid == 3):
            fam16 = s
        if nid == 1 and (fam1 is None or pid == 3):
            fam1 = s
    return fam16 or fam1


def _familias_arquivo(caminho):
    nomes = set()
    with open(caminho, "rb") as f:
        cab = f.read(12)
        if len(cab) < 12:
            return nomes
        offs = [0]
        if cab[:4] == b"ttcf":
            n = struct.unpack(">I", cab[8:12])[0]
            offs = list(struct.unpack(">%dI" % n, f.read(4 * n)))[:30]
        for off in offs:
            f.seek(off)
            h = f.read(12)
            if len(h) < 12:
                continue
            nt = struct.unpack(">H", h[4:6])[0]
            tab = f.read(16 * nt)
            for i in range(nt):
                tag, _cs, o, ln = struct.unpack(">4sIII", tab[i * 16:i * 16 + 16])
                if tag == b"name":
                    f.seek(o)
                    fam = _ler_name(f.read(min(ln, 65536)))
                    if fam:
                        nomes.add(fam)
                    break
    return nomes


def pastas_de_fontes():
    if sys.platform.startswith("win"):
        return [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts",
                Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "Windows" / "Fonts"]
    if sys.platform == "darwin":
        return [Path("/System/Library/Fonts"), Path("/Library/Fonts"), Path.home() / "Library" / "Fonts"]
    return [Path("/usr/share/fonts"), Path("/usr/local/share/fonts"),
            Path.home() / ".fonts", Path.home() / ".local" / "share" / "fonts"]


_FONTES = None


def listar_fontes():
    global _FONTES
    if _FONTES is None:
        achadas = set()
        for pasta in pastas_de_fontes():
            if not pasta.exists():
                continue
            for arq in pasta.rglob("*"):
                if arq.suffix.lower() in (".ttf", ".otf", ".ttc"):
                    try:
                        achadas |= _familias_arquivo(arq)
                    except Exception:
                        pass
        _FONTES = sorted((n for n in achadas if n and not n.startswith(".")), key=str.lower)
    return _FONTES


# ------------------------------------------------------------------------- PDF
def achar_navegador():
    forcado = os.environ.get("NAVEGADOR_PDF")
    if forcado and Path(forcado).exists():
        return forcado
    cand = []
    if sys.platform.startswith("win"):
        for var in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
            base = os.environ.get(var)
            if base:
                cand += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                         Path(base) / "Google/Chrome/Application/chrome.exe"]
    elif sys.platform == "darwin":
        cand += [Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"),
                 Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")]
    for c in cand:
        if Path(c).exists():
            return str(c)
    for nome in ("microsoft-edge", "msedge", "google-chrome", "chromium", "chromium-browser", "chrome"):
        achado = shutil.which(nome)
        if achado:
            return achado
    return None


def html_para_pdf(html, destino):
    nav = achar_navegador()
    if not nav:
        raise RuntimeError("Não encontrei o Microsoft Edge nem o Google Chrome neste computador.")
    with tempfile.TemporaryDirectory(prefix="tialu-") as tmp:
        tmp = Path(tmp)
        arq, saida = tmp / "folha.html", tmp / "folha.pdf"
        arq.write_text(html, encoding="utf-8")
        cmd = [nav, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--user-data-dir=" + str(tmp / "perfil"), "--no-pdf-header-footer",
               "--virtual-time-budget=8000", "--print-to-pdf=" + str(saida), arq.as_uri()]
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            cmd.insert(1, "--no-sandbox")
        flags = 0x08000000 if sys.platform.startswith("win") else 0  # sem janela preta
        r = subprocess.run(cmd, capture_output=True, timeout=120, creationflags=flags)
        if not saida.exists():
            raise RuntimeError("O navegador não conseguiu gerar o PDF. " + r.stderr.decode("utf-8", "ignore")[-300:])
        shutil.copy2(saida, destino)


# ------------------------------------------------------------ janela e interface
if hasattr(webview, "FileDialog"):
    DLG_ABRIR, DLG_SALVAR = webview.FileDialog.OPEN, webview.FileDialog.SAVE
else:
    DLG_ABRIR, DLG_SALVAR = webview.OPEN_DIALOG, webview.SAVE_DIALOG


def _caminho(resultado):
    if not resultado:
        return None
    return resultado[0] if isinstance(resultado, (list, tuple)) else resultado


class Api:
    """Funcoes que a tela (HTML) pode chamar."""

    def __init__(self):
        self._janela = None

    def info(self):
        return {"img_url": PASTA_IMG.as_uri() + "/"}

    def carregar(self):
        try:
            return json.loads(ARQUIVO.read_text(encoding="utf-8"))
        except Exception:
            return None

    def salvar(self, dados):
        try:
            PASTA.mkdir(parents=True, exist_ok=True)
            tmp = ARQUIVO.with_suffix(".tmp")
            tmp.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(ARQUIVO)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "erro": str(e)}

    def icones(self):
        res = {}
        for nome in ICONES:
            if nome.endswith(".png") and (PASTA_ICONES / nome).exists():
                res[nome[:-4]] = "data:image/png;base64," + base64.b64encode((PASTA_ICONES / nome).read_bytes()).decode()
            elif nome.endswith(".png"):
                res[nome[:-4]] = None
        return {"icones": res, "pronto": not icones_faltando()}

    def fontes(self):
        return listar_fontes()

    def miniatura(self, nome):
        try:
            with Image.open(PASTA_IMG / nome) as im:
                im.thumbnail((700, 700))
                im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
                buf = io.BytesIO()
                im.save(buf, "PNG")
            return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
        except Exception:
            return None

    def escolher_imagem(self):
        r = self._janela.create_file_dialog(
            DLG_ABRIR, allow_multiple=False,
            file_types=("Imagens (*.png;*.jpg;*.jpeg;*.gif;*.bmp;*.webp)", "Todos os arquivos (*.*)"))
        caminho = _caminho(r)
        if not caminho:
            return None
        try:
            with Image.open(caminho) as im:
                im.verify()
            nome = importar_imagem(caminho)
            return {"ok": True, "file": nome, "src": self.miniatura(nome)}
        except Exception as e:
            return {"ok": False, "erro": str(e)}

    def pdf_visualizar(self, html):
        try:
            fd, caminho = tempfile.mkstemp(suffix=".pdf", prefix="tialu-")
            os.close(fd)
            html_para_pdf(html, caminho)
            abrir_arquivo(caminho)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "erro": str(e)}

    def pdf_salvar(self, html, nome):
        nome = "".join(ch for ch in (nome or "atividade") if ch not in '\\/:*?"<>|')
        r = self._janela.create_file_dialog(DLG_SALVAR, save_filename=nome + ".pdf", file_types=("PDF (*.pdf)",))
        caminho = _caminho(r)
        if not caminho:
            return {"ok": False, "cancelado": True}
        if not caminho.lower().endswith(".pdf"):
            caminho += ".pdf"
        try:
            html_para_pdf(html, caminho)
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "erro": str(e)}


def aplicar_icone(janela):
    """Coloca o icone (icon.ico) na janela. So funciona no Windows; se falhar, segue sem icone."""
    ico = PASTA_ICONES / "icon.ico"
    if not sys.platform.startswith("win") or not ico.exists():
        return
    try:
        import ctypes
        hwnd = int(janela.native.Handle.ToInt64())
        user32 = ctypes.windll.user32
        for tam, tipo in ((32, 1), (16, 0)):  # 1 = icone grande, 0 = icone pequeno
            h = user32.LoadImageW(0, str(ico), 1, tam, tam, 0x10)
            user32.SendMessageW(hwnd, 0x80, tipo, h)
    except Exception:
        pass


def main():
    api = Api()
    janela = webview.create_window(NOME_APP, recurso("tia_lu.html"), js_api=api,
                                   width=1400, height=880, min_size=(1000, 640))
    api._janela = janela

    def segundo_plano():
        baixar_icones()
        aplicar_icone(janela)

    janela.events.shown += lambda: threading.Thread(target=segundo_plano, daemon=True).start()
    webview.start()


if __name__ == "__main__":
    main()
