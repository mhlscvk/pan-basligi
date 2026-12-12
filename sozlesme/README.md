# Payanda ortak kimlik şeması ve adaptör sözleşmesi (v1.0)

Tarih: 2026-12-12 · Faz 0 çıktısı · İlgili: `platform/platform-kararlari.md`, `app-manifest/`, `thread-db/01_thread_schema.sql`

Uygulama manifesti bir **modülün** platforma nasıl katıldığını tanımlar. Bu klasördeki sözleşmeler ise iki şeyi tanımlar:

1. Git'teki bir tasarım dosyasının modeldeki hangi elemana karşılık geldiği.
2. Bir aracın (build123d, Renode, FMPy, KiCad/KiBot, CalculiX …) çekirdekten nasıl iş aldığı ve sonucu nasıl döndürdüğü.

## Dosyalar

| Dosya | İçerik |
| --- | --- |
| `payanda-ids.schema.json` | Ortak kimlik ve değer tanımları (diğer şemalar buradan başvurur) |
| `adapter-job.schema.json` | Orkestratörün adaptöre verdiği iş (`job.json`) |
| `adapter-result.schema.json` | Adaptörün döndürdüğü sonuç (`result.json`) |
| `repo-binding.schema.json` | Tasarım deposu kökündeki `.payanda/binding.yaml` |
| `validate_contract.py` | Yapısal ve anlamsal doğrulayıcı (`pip install jsonschema pyyaml`) |
| `examples/` | Pan başlığı örnekleri: gövde kütlesi (build123d), ünite kütlesi + PAN-VC-007 hükmü, mekanik depo bağlama dosyası, 12 hatalı sonuç |

Çalıştırma:

```
python3 validate_contract.py --selftest
python3 validate_contract.py examples/pan-unite-kutle.job.json examples/pan-unite-kutle.result.json
python3 validate_contract.py --binding examples/pan-mekanik.binding.yaml
```

## 1. Kimlik şeması

| Kimlik | Biçim | Kalıcı mı | Sahibi |
| --- | --- | --- | --- |
| Thread kimliği | `pyd:<kiracı>:<Tip>:<anahtar>` | Evet, tek doğruluk kaynağı | thread |
| Model elemanı anahtarı | SysML v2 eleman UUID'si (thread kimliğinin anahtarı) | Evet | sistem (Systemodel) |
| Koşu kimliği | `pyd:<kiracı>:Run:<ULID>` | Evet, zamana göre sıralı | orkestratör |
| Nitelikli ad | `Paket::Tanım::nitelik` | Hayır, yeniden adlandırmada değişir | sistem |
| Parça numarası | `PYD-<AAA>-<NNNN>` (kiracı şablonu) | Evet, Item'a bağlı | plm |
| Gereksinim / doğrulama kısa adı | `PAN-007`, `PAN-VC-007` | Evet, model içinde | sistem |
| Dosya içeriği | sha256 | Evet, içerik değişince değişir | cad / elektronik / yazilim / sim |

Kurallar:

- **K1:** Sözleşmelerde bir model elemanına başvuru (`ref`), `threadId` ya da `qualifiedName` alanlarından en az birini taşır. Orkestratör işi oluştururken `threadId`'yi doldurur. Elle yazılan dosyalarda nitelikli ad yeterlidir, orkestratör onu çözer.
- **K2:** Tasarım dosyalarının içine model kimliği gömülmez. Eşleme deponun `.payanda/binding.yaml` dosyasında tek yerde tutulur: dosya yolu → parça tanımı + parça numarası + adaptör + parametre eşlemesi. Böylece bir dosyayı taşımak ya da yeniden adlandırmak tek satır değişikliğidir.
- **K3:** Aynı parametrenin bütçe, hesaplanan ve ölçülen değerleri ayrı niteliklerde tutulur ve her biri `@ValueSource` ile işaretlenir (PayandaCore kuralı). Örnekte `massBudget` ve `massComputed`. `massComputed` modelde yoksa geri yazım onu `@ValueSource { source = ValueSourceKind::computed; sourceRef = "<runId>"; }` ile ekler.
- **K4:** Birimler SysML v2 SI kütüphanesindeki sembollerle yazılır; birimsiz değerlerde birim `'1'` olur. Geri yazımda birim dönüşümü yapılmaz: çıktının birimi, işte beklenen birimle aynı olmak zorundadır.

## 2. Adaptör sözleşmesi

```
değişiklik / elle / baseline
        │
orkestratör ──job.json──▶ adaptör kapsayıcısı (ağsız, imaj digest ile sabit)
        ▲                      │
        └──── result.json ◀────┘  + çıktı dosyaları (koşu deposu: runs/<ULID>/)
        │
doğrula (şema + R1–R10) ─▶ geri yazım: computed değerler, Evidence, DesignArtifact
```

- Adaptör yalnızca **yerel bağlama adlarını** görür (`envelopeLength`, `totalMass` …), model kimliklerini bilmek zorunda değildir. Adaptör yazmak bu yüzden basittir: JSON oku, aracı çalıştır, JSON yaz.
- Kapsayıcı ağsız çalışır. Gereken her şey işin ve girdi dosyalarının içindedir (hash'lerle sabit). GPL/AGPL araçlar ayrı süreç ve ayrı kapsayıcıda kalır; kod bağlanmaz (karar 10).
- Aynı `inputsHash` ve aynı imaj, aynı sonucu verir; orkestratör böyle bir koşuyu yeniden çalıştırmayabilir.
- **Dört değerli hüküm:**
  - `passed` (geçti), `failed` (kaldı), `inconclusive` (belirsiz): ölçütten hesaplanır.
  - `error`: koşu başarısız oldu; kanıt değildir. Bu yüzden modele Evidence olarak yazılmaz, yalnızca koşu kaydında kalır. PayandaCore'daki üç değerli `EvidenceResult` olduğu gibi kalır.
- Sonuç, işin güvenlik etiketini devralır; daha düşük derece kabul edilmez.

## 3. Anlamsal kurallar

| Kural | Denetlenen |
| --- | --- |
| J1 | Bir doğrulama vakası işte bir kez listelenir |
| J2 | Doğrulama vakası kısa adı `-VC-` içerir |
| J3 | Ölçütün çıktısı işin `outputs` listesinde tanımlıdır |
| J4 | Ölçüt sınırının birimi, çıktının birimiyle aynıdır |
| J5 | Her çıktının birimi vardır |
| R1 | Sonucun `jobId`'si işinkiyle aynıdır |
| R2 | Adaptör adı ve sürümü işle aynıdır |
| R3 | Bitiş zamanı başlangıçtan sonradır |
| R4 | `succeeded` dışındaki durumda çıktı yazılmaz ve tüm hükümler `error` olur |
| R5 | Başarılı koşuda beklenen her çıktı vardır ve birimi doğrudur |
| R6 | İşte tanımlı olmayan çıktı yoktur |
| R7 | İşteki her doğrulama vakası için tam bir hüküm vardır, fazlası yoktur |
| R8 | Hüküm ve pay, ölçüt yeniden hesaplanarak denetlenir (belirsizlik bandı dahil) |
| R9 | Ortam imajı işteki imajla aynıdır |
| R10 | Sonucun gizlilik derecesi işinkinden düşük değildir |
| B1 | Bağlama dosyasında aynı yol iki kez geçmez |
| B2 | Dosya biçimi deponun disipliniyle uyumludur |
| B3 | Tanımlanan parça, bağlı model paketinin içindedir |

Yapısal denetim ayrıca şunları sağlar: imaj digest ile sabitlenmiştir; çıktı yolları göreli olup `..` içermez; geri yazım türü yalnızca çekirdeğin yazma hakları olan `computed` ya da `measured` olabilir; adaptör ağsız çalışır.

## Test sonucu (2026-12-12)

- `pan-govde-kutle` (iş + sonuç), `pan-unite-kutle` (iş + sonuç), `pan-mekanik.binding.yaml`: GEÇERLİ.
- `bad.result.json`: 12 hatanın tamamı yakalandı, REDDEDİLDİ.
- R8 sınır testi:
  - 1,48 kg ile "geçti" denirse: belirsizlik bandı %2 olduğu için "belirsiz olmalı" uyarısı verir.
  - 1,62 kg ile "geçti" denirse: "kaldı olmalı" uyarısı verir.
  - 1,39 kg ile "geçti": tutarlı.
- Örnekteki model commit'i, Systemodel'deki `PanBasligi.sysml`'in ilk commit'idir (06aa6bd2…). sha256 ve imaj digest değerleri yer tutucudur.

## Açık noktalar

- `inputsHash` için kanonik JSON biçimi seçilmedi; öneri RFC 8785 (JCS).
- Adaptörler, sahip modülün (cad, sim) manifestinde `deployment.workers` ile kaydedilecek. Manifestte adaptör listesi alanı yok; gerekirse manifest 1.1'e eklenecek.
- Olay yükü şemaları (`ModelChanged` → orkestratörün iş üretmesi) henüz yazılmadı. Dilim 1a'da etki analiziyle birlikte yazılacak.
- Pan başlığı modelinde `massComputed` nitelikleri henüz yok; ilk geri yazımla oluşacak (K3).
