"""Doğrulama CI'ının modeli canlı Systemodel'den çekmesi (karar: 13 Aralık 2026).

CI, depodaki `models/PanBasligi.sysml` kopyasıyla değil, Systemodel'deki ana dalın son commit'iyle koşar ve
koştuğu commit'in kimliğini ve oluşma zamanını `ozet.json`'a yazar; Payanda kanıtın eskiyip eskimediğini bu
commit'le kesin bilir. Gerekli ortam değişkenleri (hepsi yoksa depodaki kopya kullanılır, commit yazılmaz):

  PAYANDA_SYSML_TOKEN    salt okuma (`sysml-api:read`) token'ı; GitHub Actions sırrı, hiçbir yere yazılmaz
  PAYANDA_SYSML_PROJECT  Systemodel projesinin SysML v2 API kimliği (uuid; sır değil, Actions değişkeni)
  PAYANDA_SYSML_FILE     (isteğe bağlı) modelin dosya adı; varsayılan PanBasligi.sysml
  PAYANDA_SYSML_URL      (isteğe bağlı) varsayılan https://systemodel.com/api/sysml/v2

Yalnızca standart kütüphane. Token günlüğe, hata iletisine ya da çıktıya yazılmaz.
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request

VARSAYILAN_URL = "https://systemodel.com/api/sysml/v2"
VARSAYILAN_DOSYA = "PanBasligi.sysml"
ZAMAN_ASIMI = 60


class CanliModelHatasi(Exception):
    pass


def yapilandirildi(env=None):
    env = os.environ if env is None else env
    return bool(env.get("PAYANDA_SYSML_TOKEN") and env.get("PAYANDA_SYSML_PROJECT"))


def _al(taban, yol, token, acik=urllib.request.urlopen):
    req = urllib.request.Request(taban.rstrip("/") + yol, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/json"})
    try:
        with acik(req, timeout=ZAMAN_ASIMI) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise CanliModelHatasi(f"Systemodel {yol.split('?')[0]} -> HTTP {e.code}") from None
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise CanliModelHatasi(f"Systemodel {yol.split('?')[0]} okunamadı: {type(e).__name__}") from None


def cek(env=None, acik=urllib.request.urlopen):
    """Ana dalın son commit'indeki model dosyasını okur. Dönüş: {metin, commit, olusma, sha256}.
    Commit ayrıştırması sürüyorsa ya da başarısızsa hata verir: eksik modelle doğrulama yapılmaz."""
    env = os.environ if env is None else env
    token, proje = env["PAYANDA_SYSML_TOKEN"], env["PAYANDA_SYSML_PROJECT"]
    taban = env.get("PAYANDA_SYSML_URL") or VARSAYILAN_URL
    dosya = env.get("PAYANDA_SYSML_FILE") or VARSAYILAN_DOSYA
    p = urllib.parse.quote(proje, safe="")
    pr = _al(taban, f"/projects/{p}", token, acik)
    dal = _al(taban, f"/projects/{p}/branches/{urllib.parse.quote(pr['defaultBranch']['@id'], safe='')}", token, acik)
    commit = dal["head"]["@id"]
    c = _al(taban, f"/projects/{p}/commits/{commit}", token, acik)
    durum = (c.get("x-systemodel-parse") or {}).get("status")
    if durum not in ("ok", "partial"):
        raise CanliModelHatasi(f"commit {commit[:8]} ayrıştırma durumu {durum!r}; model sabit değil")
    f = _al(taban, f"/projects/{p}/commits/{commit}/x-systemodel-files/{urllib.parse.quote(dosya, safe='')}", token, acik)
    if not isinstance(f.get("content"), str):
        raise CanliModelHatasi("dosya metni gelmedi")
    return {"metin": f["content"], "commit": commit, "olusma": c["created"], "sha256": f.get("sha256")}
