# Payanda lisans politikası ve SBOM (v1.0)

Tarih: 2026-12-12 · Faz 0 çıktısı · İlgili kararlar: 1 (önce kendi kullanım, sonra SaaS ve yerinde kurulum), 10 (AGPL değiştirmeden, ayrı kapsayıcıda) · `platform/platform-kararlari.md`

Bu belge mühendislik politikasıdır, hukuki görüş değildir. Karar 1 gereği, KOBİ'lere dağıtıma geçmeden önce (Faz 5 kapı koşulu) hukuki inceleme yaptırılacak.

## Dosyalar

| Dosya | İçerik |
| --- | --- |
| `policy.yaml` | Makinenin okuyacağı politika: lisans → kategori, kategori → izinli kullanım biçimleri ve yükümlülükler |
| `components.yaml` | MVP bileşen envanteri: SPDX lisansı, kullanım biçimi, nerede çalıştığı, kaynak |
| `license_gate.py` | Lisans kapısı: CycloneDX SBOM'u politikaya ve envantere karşı denetler (`pip install pyyaml`) |
| `examples/` | build123d-mass adaptörü ve KiBot adaptörü imajları (geçer), bozuk çekirdek imajı (4 ihlal) |

```
python3 license_gate.py --selftest
python3 license_gate.py --inventory
python3 license_gate.py sbom.cdx.json
```

## 1. Kurallar

Kullanım biçimleri:

- `link`: Payanda koduna kütüphane olarak bağlanır.
- `process`: ayrı süreç ya da ayrı kapsayıcı olarak çağrılır.
- `service`: ağ üzerinden ayrı servis olarak çalışır.
- `dev`: yalnız geliştirme ve CI aracıdır, ürünle dağıtılmaz.

| Kategori | Örnek lisanslar | İzinli kullanım | Yükümlülük |
| --- | --- | --- | --- |
| İzin verici | MIT, BSD, Apache-2.0, PostgreSQL, PSF | Hepsi | Telif ve lisans metni NOTICE dosyasında |
| Zayıf copyleft | LGPL, MPL-2.0, EPL-2.0 | Hepsi | Kütüphanenin kendisi değiştirilmez (değiştirilirse değişiklik yayımlanır); kullanıcı tarafından değiştirilebilir halde bırakılır (dinamik bağ, ayrı Python paketi) |
| Güçlü copyleft | GPL-2.0, GPL-3.0 | process, service, dev | Payanda koduna bağlanmaz. Yerinde kurulumda kaynak teklifi verilir |
| Ağ copyleft | AGPL-3.0 | process, service, dev | Değiştirilmez (envanterde `modified: false`), ayrı kapsayıcıda çalışır. Yerinde kurulumda kaynak teklifi verilir |
| Yasak | SSPL, BUSL, Elastic-2.0, Commons Clause, lisansı belirsiz | Hiçbiri | Kullanılmaz |

SPDX ifadeleri şöyle değerlendirilir:

- `A OR B`: alıcı seçebildiği için en izin verici dal geçerli.
- `A AND B`: en kısıtlayıcı dal geçerli.
- `A WITH istisna`: istisna kaydedilir, temel lisansın kategorisi değişmez.

**Çıktılar.** Aracın lisansı, kullanıcının girdisinden ürettiği dosyaya (STEP, Gerber, analiz sonucu) geçmez. Tek özel durum OpenModelica'nın ürettiği FMU'lar: içlerindeki çalışma zamanı kodu "OpenModelica Run-Time System" lisansıyla gelir ve BSD-3 seçeneği vardır. FMU dağıtılırken BSD-3 metni yanına konur.

## 2. MVP bileşenleri (teyit 2026-12-12)

| Bileşen | Lisans | Kullanım | Not |
| --- | --- | --- | --- |
| PostgreSQL + Apache AGE | PostgreSQL, Apache-2.0 | service | thread veritabanı |
| SysML v2 Pilot | LGPL-3.0-or-later | process | Systemodel doğrulama motoru, değiştirilmeden |
| build123d | Apache-2.0 | link | |
| cadquery-ocp (OCCT) | LGPL-2.1-only WITH OCCT-exception-1.0 | link | Değiştirilebilir Python tekerleği olarak |
| FreeCAD | LGPL-2.1-or-later | process | cad sunucu çekirdeği |
| CalculiX | GPL-2.0-or-later | process | Faz 2 |
| Elmer | GPL-2.0-or-later (ElmerSolver kütüphanesi LGPL) | process | Faz 2 |
| KiCad | GPL-3.0-or-later | process | `pcbnew` Python modülü yalnız elektronik adaptörü imajında |
| KiBot | AGPL-3.0-only | process, değiştirilmeden | Ayrı kapsayıcı |
| Renode | MIT | process | |
| OpenModelica | AGPL-3.0-only (OSMC-PL 1.8, üye olmayanlar için AGPL modu) | process, değiştirilmeden | Araştırmada GPL-3 sanılıyordu; güncel sürümde AGPL. Karar 10'a uyuyor |
| FMPy | BSD-2-Clause | link | |
| STM32Cube HAL | BSD-3-Clause | link | Firmware |
| StrictDoc | Apache-2.0 | process | |
| syft | Apache-2.0 | dev | SBOM üretimi |

## 3. SBOM akışı

1. CI her imajı oluşturur. `syft <imaj> -o cyclonedx-json` ile SBOM üretir (CycloneDX 1.6).
2. Payanda'ya özgü bilgiler SBOM'a özellik olarak eklenir:
   - imaj düzeyinde `payanda:defaultUsage`;
   - bileşen düzeyinde, gerektiğinde `payanda:usage` ve AGPL için `payanda:modified=false`.
3. `license_gate.py` çalışır. Hata varsa imaj kayda gönderilmez. Envanterle kategori farkı uyarı olarak bildirilir; envanter güncellenir.
4. SBOM imajın digest'iyle birlikte saklanır. Adaptör sonucundaki `environment.image` digest'i (bkz. `sozlesme/`) bu SBOM'u gösterir. Böylece her kanıt, onu üreten yazılımın tam bileşen listesine bağlanır.
5. Kapı, yükümlülük listesini de üretir: NOTICE'a girecekler, yerinde kurulumda kaynak teklifi gerekenler, değiştirilebilir bırakılacaklar. Yerinde kurulum paketinin `THIRD_PARTY_NOTICES` dosyası bu listeden oluşturulur.

## Test sonucu (2026-12-12)

- Envanter (19 bileşen): GEÇTİ.
- build123d-mass adaptörü imajı: GEÇTİ. NOTICE için 4 bileşen; değiştirilebilir bırakılacak 2 bileşen (OCCT, certifi).
- KiBot adaptörü imajı: GEÇTİ. Kaynak teklifi gereken 2 bileşen (KiCad, KiBot).
- Bozuk çekirdek imajı: 4 ihlalin hepsi yakalandı, REDDEDİLDİ.
  - GPL'li KiCad modülü çekirdeğe bağlanmış.
  - AGPL'li OpenModelica için "değiştirilmedi" kaydı yok.
  - Yasak lisans (BUSL) var.
  - Lisansı belirsiz paket var.
- Aynı imajda "GPL-2.0 OR MIT" ifadesi MIT olarak, ayrı süreçteki CalculiX de geçerli sayıldı.

## Açık noktalar

- **Payanda kodunun kendi lisansı.** Şimdilik `LicenseRef-Payanda-Proprietary` (kapalı). Açık çekirdek ya da tamamen açık kaynak seçeneği system2product.com vitriniyle birlikte Faz 5'te değerlendirilecek.
- **Systemodel'deki Pilot entegrasyonu.** Pilot'un Systemodel'de ayrı JVM süreci olarak çalıştığı varsayıldı. Aynı süreçte gömülüyse LGPL kuralı (değiştirilebilir bırakma) uygulanmalı; bu doğrulanacak.
- **OSMC üyeliği.** FMU dağıtımı için gerekmiyor; OpenModelica'yı değiştirmek istersek gündeme gelir.
- **SBOM'da paket adı eşleşmesi.** syft paket adlarını ekosistem biçimiyle yazar (ör. `pkg:pypi/build123d`). İlk CI kurulumunda envanterdeki adlar purl ile eşlenecek.
- **Hukuki inceleme.** Faz 5 kapı koşulu (karar 1).
