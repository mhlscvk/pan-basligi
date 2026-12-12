# Dilim 1b — elektronik ve belge görünümü (2026-12-12)

Pan başlığı sürücü kartı (SurucuKart, PYD-PAN-0030) için model ↔ KiCad ↔ firmware tutarlılığı ve gereksinim belgesi.

## Bileşenler
| Parça | Ne yapar |
|---|---|
| `kicad_skeleton.py` | Modelden KiCad 7 iskeleti: şema (4 bileşen, `PN` alanı model parça numarası, 14 ağ) ve zarftan kart dış hattı (60 x 50 mm). Çıktı deterministik. Yer tutucu semboller; gerçek bileşen ve ayak izi tasarımcıda. |
| `pan-elektronik/` | Üretilmiş iskelet + `.payanda/binding.yaml` (`domain: electronic`, `format: KiCad`, `adapter: kicad-check`). |
| `adapters/kicad_check/adapter.py` | `kicad-cli` ile netlist; üç karşılaştırma: parça listesi (PN), firmware pin haritası (`pan-yazilim/pins.yaml`), kart dış hattı (±0,1 mm). Çıktı `boardMismatch` (0 olmalı). |
| `strictdoc_export.py` | Modelden StrictDoc `.sdoc` (UID = PAN-xxx, ölçüt, tahsis ve doğrulama vakası yorumda). `strictdoc export` ile HTML ve ReqIF üretildi. Model tek kaynak; belge türetilmiştir. |
| `strictdoc/gereksinimler.sdoc` | Güncel modelden üretilmiş 10 gereksinimli belge. |
| `fab_package.py` | `kicad-cli` ile Gerber (Cu, maske, serigrafi, kart kenarı), delik, dizgi konumu ve BOM zip'i (10 dosya). |
| `elec_test.py` | Tutarlılık testi (aşağıda). |

Modele eklendi: **PAN-010** (kart tutarlılığı, `boardMismatch <= 0`, SurucuKart) ve **PAN-VC-010** doğrulama vakası. Orkestratör `elec_repo_dir` ile elektronik adımını koşturur; etki analizi kart dosyalarının ve pin haritasının özetini izler (değişirse PAN-VC-010 şüpheli).

## Sonuçlar
- Tutarlı kart: PAN-VC-010 passed (`boardMismatch` 0).
- Firmware `STEP: PA4` bildirince (kartta PA0): failed (1).
- Pin düzeltilince: passed.
- Modelde kart uzunluğu 60 → 70 mm (kart yeniden üretilmeden): failed (dış hat uyumsuz).
- Etki analizi testi (`dilim1a/impact_test.py`, 9 senaryo) bozulmadı: hepsi uyumlu.
- Tam döngü (model PAN-001…010): PAN-VC-002/006/007/008/009/010 passed.

## Sapmalar ve sınırlar
- **KiBot yerine kicad-cli.** KiBot (AGPL) kurulmadı: bu iskelette gereken çıktılar kicad-cli'de var. Gerçek tasarıma geçilince KiBot ayrı kapsayıcıda eklenir (karar 10).
- **KiCad 7.0.11** (Ubuntu paketi). Elektronik brief'i 9 ya da 10 öngörüyordu; resmî sürüm seçimi açık.
- ERC/DRC çalıştırılmadı: iskeletteki semboller yer tutucu (tüm bacaklar pasif); ERC anlamlı olmaz. Gerçek semboller gelince adaptöre eklenir.
- Pin haritasında yalnız `STEP` firmware'de gerçekten sürülüyor; `DIR` ve `EN` bildirilmiş ama firmware iskeleti henüz sürmüyor.
- Ağsız çalıştırma: kicad-check de `limits.network=false` ile ağ ad alanında koşar.
- KiCanvas (tarayıcıda şema görüntüleme) ve elektronik.payandalab.com ekranları bu dilimde yok.
