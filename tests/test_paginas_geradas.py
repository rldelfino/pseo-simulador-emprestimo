"""O site gerado: SEO básico, medição (Umami), CSP, sitemap enxuto e nenhum dado pessoal."""
import datetime
import os
import re

import pytest

import gerador_emprestimo as g

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("site")
    g.gerar_site(str(pasta), hoje=datetime.date(2026, 11, 13))
    return pasta


def ler(site, nome):
    return (site / nome).read_text(encoding="utf-8")


def test_home_tem_seo_basico(site):
    html = ler(site, "index.html")
    assert '<link rel="canonical" href="https://emprestimo.datalabglobal.com/">' in html
    assert 'content="index,follow' in html
    assert "<h1" in html and html.count("<h1") == 1
    assert "Atualizado em 13/11/2026" in html
    assert g.CNPJ in html and g.RAZAO_SOCIAL in html
    assert "análise de crédito" in html


def test_umami_sem_cookies_e_id_certo(site):
    html = ler(site, "index.html")
    assert 'data-website-id="ba3c0b88-59e8-47dd-866d-0b05e5e7dae9"' in html
    assert "https://cloud.umami.is/script.js" in html
    js = ler(site, "simulador.js")
    for ev in ("usou-simulador-emprestimo", "abriu-confirmacao", "cta-parceiro", "cta-parceiro-sem-preenchimento", "copiou-link", "usou-proposta-propria"):
        assert "'" + ev + "'" in js, ev
    assert "-pix" not in js  # eventos antigos (usou-simulador-pix, cta-pix) foram renomeados
    assert "adsbygoogle" not in html


def test_csp_libera_umami_e_parceiro_e_nada_a_mais(site):
    cab = ler(site, "_headers")
    assert "https://cloud.umami.is" in cab and "https://gateway.umami.is" in cab
    assert "https://api.triagem.digital" in cab
    assert "frame-ancestors 'none'" in cab
    assert "'unsafe-inline'" not in cab and "'unsafe-eval'" not in cab
    assert "object-src 'none'" in cab and "Cross-Origin-Opener-Policy: same-origin" in cab


def test_texto_pequeno_nao_usa_cinza_de_baixo_contraste():
    # slate-500 sobre o fundo escuro dá cerca de 4:1 (o mínimo para texto pequeno é 4,5:1)
    import layout
    assert "text-slate-500" not in layout.HOME_MAIN and "text-slate-500" not in layout.LAYOUT


def test_html_sem_script_ou_estilo_inline(site):
    html = ler(site, "index.html")
    # dados estruturados (application/ld+json) não executam e não são bloqueados pela CSP
    assert not re.search(r'<script(?![^>]*\bsrc=)(?![^>]*application/ld\+json)[^>]*>', html)
    assert " style=" not in html and "<style" not in html


def test_sitemap_e_robots(site):
    sm = ler(site, "sitemap.xml")
    urls = re.findall(r"<loc>([^<]+)</loc>", sm)
    assert urls and all(u.startswith(g.DOMINIO + "/") for u in urls)
    assert len(urls) <= 30
    assert "404" not in sm
    robots = ler(site, "robots.txt")
    assert "Sitemap: " + g.DOMINIO + "/sitemap.xml" in robots


def test_llms_txt_tem_a_conta_e_o_aviso(site):
    txt = ler(site, "llms.txt")
    assert "0,5479" in txt and "análise de crédito" in txt and g.CNPJ in txt


def test_404_com_noindex(site):
    assert "noindex" in ler(site, "404.html")


def test_calculo_js_embute_a_mesma_tabela(site):
    js = ler(site, "calculo.js")
    assert '"table_uuid": "0IHX41YEUXXD"' in js or '"table_uuid":"0IHX41YEUXXD"' in js
    assert "148.97" in js and "3621.21" in js
    assert "@@" not in js


def test_nenhum_marcador_sobrando(site):
    for nome in ("index.html", "llms.txt", "_headers", "404.html"):
        assert "@@" not in ler(site, nome), nome


def test_sem_cpf_ou_telefone_no_codigo():
    """LGPD: nada de CPF/telefone gravado em arquivos do projeto (fora da cópia de origem)."""
    padroes = [re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"), re.compile(r"\(\d{2}\)\s?9?\d{4}-\d{4}")]
    ignorar = {"origem-hub", "node_modules", "graphify-out", ".git", "__pycache__", ".pytest_cache"}
    for raiz, pastas, arquivos in os.walk(RAIZ):
        pastas[:] = [p for p in pastas if p not in ignorar]
        for a in arquivos:
            if not a.endswith((".py", ".js", ".html", ".json", ".md", ".yml", ".txt", ".xml")):
                continue
            if a == "package-lock.json":
                continue
            texto = open(os.path.join(raiz, a), encoding="utf-8", errors="ignore").read()
            for p in padroes:
                assert not p.search(texto), (a, p.pattern)


def _json_ld(html):
    import json
    return [json.loads(m) for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


def test_organizacao_tem_logo_e_paginas_internas_tem_trilha(site):
    home = _json_ld(ler(site, "index.html"))
    org = [n for blk in home for n in blk.get("@graph", []) if n.get("@type") == "Organization"][0]
    assert org["logo"]["url"].endswith("/apple-touch-icon.png") and org["logo"]["width"] >= 112
    for slug in ("como-funciona", "metodologia", "privacidade", "dados-abertos"):
        blocos = _json_ld(ler(site, slug + ".html"))
        trilha = [b for b in blocos if b["@type"] == "BreadcrumbList"]
        assert len(trilha) == 1, slug
        itens = trilha[0]["itemListElement"]
        assert [i["position"] for i in itens] == [1, 2] and itens[1]["item"].endswith("/" + slug)


def test_dados_abertos_traz_dataset_dos_dois_conjuntos(site):
    blocos = _json_ld(ler(site, "dados-abertos.html"))
    datasets = [b for b in blocos if b["@type"] == "Dataset"]
    assert len(datasets) == 2
    for d in datasets:
        assert d["license"].startswith("https://") and d["isAccessibleForFree"] is True
        assert {x["encodingFormat"] for x in d["distribution"]} == {"text/csv", "application/json"}
        assert all(x["contentUrl"].startswith("https://emprestimo.datalabglobal.com/dados/") for x in d["distribution"])
        assert d["variableMeasured"] and d["sameAs"]
    assert any("temporalCoverage" in d for d in datasets)


def test_home_explica_o_que_e_e_corrige_os_nomes_antigos(site):
    home = ler(site, "index.html")
    assert "empréstimo pessoal em que o limite do seu cartão de crédito é a fonte do dinheiro" in home
    assert "O que acontece com o limite do cartão?" in home
    # os nomes que circulam em anúncios aparecem só na FAQ que os corrige
    assert "Já vi isso chamado de “Pix no cartão”, “Pix parcelado” ou “saque do limite”" in home
    assert "Não é um Pix pago com cartão nem um crédito por Pix" in home


def test_js_com_versao_no_endereco_tem_cache_imutavel():
    for nome in ("calculo.js", "simulador.js", "menu.js"):
        trecho = g.HEADERS.split("/" + nome)[1].split("\n\n")[0]
        assert "immutable" in trecho, nome


def test_umami_so_conta_no_endereco_real(site):
    import os
    paginas = [n for n in os.listdir(site) if n.endswith(".html") and "cloud.umami.is/script.js" in ler(site, n)]
    assert "index.html" in paginas
    for n in paginas:
        assert 'data-domains="emprestimo.datalabglobal.com"' in ler(site, n), n


def test_llms_txt_aponta_para_os_outros_simuladores(site):
    txt = ler(site, "llms.txt")
    for url, _ in g.OUTROS_SIMULADORES:
        assert "](" + url + ")" in txt, url
