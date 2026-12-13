"""canli_model birim testi (ağsız): python3 dilim1a/canli_model_test.py"""
import io
import json
import sys
import urllib.error
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import canli_model  # noqa: E402

C = "11111111-2222-4333-8444-555555555555"
ENV = {"PAYANDA_SYSML_TOKEN": "gizli-deger", "PAYANDA_SYSML_PROJECT": "pp"}


def sahte(parse="ok", dosya_metni="package PanBasligi {}"):
    gorulen = []

    def acik(req, timeout=0):
        gorulen.append((req.full_url, req.headers.get("Authorization")))
        u = req.full_url
        if u.endswith("/projects/pp"):
            b = {"defaultBranch": {"@id": "br"}}
        elif u.endswith("/branches/br"):
            b = {"head": {"@id": C}}
        elif u.endswith(f"/commits/{C}"):
            b = {"created": "2026-12-13T10:00:00.000Z", "x-systemodel-parse": {"status": parse}}
        elif u.endswith("/x-systemodel-files/PanBasligi.sysml"):
            b = {"name": "PanBasligi.sysml", "sha256": "aa", "content": dosya_metni}
        else:
            raise urllib.error.HTTPError(u, 404, "yok", {}, None)
        return io.BytesIO(json.dumps(b).encode())
    acik.gorulen = gorulen
    return acik


def main():
    assert canli_model.yapilandirildi(ENV) and not canli_model.yapilandirildi({"PAYANDA_SYSML_TOKEN": "x"})
    a = sahte()
    r = canli_model.cek(ENV, a)
    assert r == {"metin": "package PanBasligi {}", "commit": C, "olusma": "2026-12-13T10:00:00.000Z", "sha256": "aa"}, r
    assert all(h == "Bearer gizli-deger" for _, h in a.gorulen)
    try:
        canli_model.cek(ENV, sahte(parse="pending"))
        raise SystemExit("pending commit reddedilmeliydi")
    except canli_model.CanliModelHatasi as e:
        assert "gizli-deger" not in str(e) and "pending" in str(e)
    try:
        canli_model.cek(dict(ENV, PAYANDA_SYSML_FILE="yok.sysml"), sahte())
        raise SystemExit("olmayan dosya hata vermeliydi")
    except canli_model.CanliModelHatasi as e:
        assert "404" in str(e) and "gizli-deger" not in str(e)
    print("canli_model testi tamam")


main()
