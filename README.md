# pan-basligi — Payanda doğrulama örnek deposu

Tek eksenli motorlu yönlendirme ünitesi (pan başlığı, PYD-PAN-0001) için model, kod ve doğrulama döngüsü. Payanda (`dogrulama.payandalab.com`) bu deponun CI sonucunu okur; kodu kendi sunucusunda çalıştırmaz.

## Yapı
| Klasör | İçerik |
| --- | --- |
| `models/PanBasligi.sysml` | Sistem modelinin yerel kopyası (kaynak: Systemodel, PayandaCore projesi) |
| `dilim1a/` | Orkestratör, adaptörler (build123d kütle, Renode gecikme ve STEP, FMPy dönüş), etki analizi, firmware ve simülasyon depoları |
| `dilim1b/` | KiCad iskeleti ve kart denetimi (PAN-010), StrictDoc çıktısı, üretim paketi |
| `sozlesme/` | Adaptör iş/sonuç sözleşmesi (JSON Schema) ve doğrulayıcı |
| `lisans/` | Lisans politikası ve SBOM kapısı |

## CI
`.github/workflows/dogrulama.yml` her push'ta döngüyü koşturur ve sonucu `payanda-dogrulama` adlı artifact'e yükler:
- `ozet.json`: adım başına durum, hüküm, değer; kaynak commit; model özeti
- `kosular/<koşu>/job.json` ve `result.json`: sözleşmeye uygun iş ve sonuç

Model bu CI'da değiştirilmez. Kanıtı modele yazmak Payanda'nın işidir.

## Yerelde
```
pip install -r requirements.txt
python3 dilim1a/ci_calistir.py payanda-dogrulama
```
Gerekenler: `arm-none-eabi-gcc`, `kicad-cli` (KiCad 7+), Renode 1.15.3 (`PAYANDA_RENODE`).

Yalnızca bazı test durumlarını koşturmak için `PAYANDA_VAKALAR` kısa adları virgülle alır (ör. `PAYANDA_VAKALAR=PAN-VC-007,PAN-VC-010`). Payanda'nın sunucudaki koşucusu seçili koşumda bunu verir. Seçilen durumu kapsamayan işler koşmaz (toplam kütle seçilirse parça kütleleri ona girdi olduğu için koşar), yazılım yalnızca yazılım durumu seçilince derlenir. Değişken yoksa ya da boşsa hepsi koşar; CI'da hep böyledir. Test: `python3 dilim1a/secim_test.py` (adaptör çalıştırmaz).

Toplam kütle ürün ağacının her kademesini sayar: alt parçalarının hepsinin kütlesi bulunan tanımda toplam onlardan gelir (kendi `massBudget`'i hedeftir), biri eksikse tanımın kendi kütlesi kullanılır; elektronik kartın kendi kütlesi üstündeki bileşenleri içerir; yazılım sayılmaz. Kütlesi hiç bulunamayan bir dal varsa koşu başarısız olur ve dalın adını söyler. Test: `python3 dilim1a/kutle_test.py`.

## Sınırlar
Sonuçlar benzetimdir, ölçüm değil. Motor eğrisi veri sayfası sabitlerinden hesaplanmış ideal eğridir; sürücü gerilim payı (0,9), sürtünme (0,03 N·m) ve sönüm oranı (0,1) varsayımdır. Firmware gerçek STM32G071 deposunun yerine geçmeyen bir iskelettir. KiCad şeması yer tutucu sembollerle modelden üretilmiştir (ERC/DRC koşulmadı).

## Canlı model

CI modeli Systemodel'den çeker: sır `PAYANDA_SYSML_TOKEN` (salt okuma, `pan-basligi-ci`, bitiş 13 Aralık 2027) ve değişken `PAYANDA_SYSML_PROJECT`. İkisi de yoksa depodaki kopya kullanılır. Kurulum: payanda-platform `docs/devir/canli-model-kurulumu.md`.
