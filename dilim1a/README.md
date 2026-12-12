# Dilim 1a — kütle, komut gecikmesi ve dönüş süresi döngüsü (build123d, Renode, FMPy, orkestratör)

Hedef: pan başlığı gövdesinin hesaplanan kütlesi modele otomatik geri yazılır; toplam kütle PAN-007'ye karşı hükme bağlanır.

## Akış
1. `orchestrator.py` modeli okur (`modelio.py`), `.payanda/binding.yaml`'daki parametrik parçalar için CAD işi üretir.
2. `build123d-mass` adaptörü betiği (özeti işte sabit) çalıştırır, hacimden kütle ve STEP üretir.
3. `mass-rollup` adaptörü `<ad>Mass × <ad>Qty` toplar; ölçüt varsa hüküm (passed/failed/inconclusive) SDK'dan gelir.
4. Her iş/sonuç `sozlesme/validate_contract.py` ile doğrulanır; yalnızca doğrulanmış sonuç modele yazılır.
5. Geri yazılan makine alanları: `massComputed` (+ `@ValueSource`) ve doğrulama kullanımında `@Evidence`. `error` kanıt değildir, yazılmaz.

## Firmware SIL: komut gecikmesi (PAN-006 / PAN-VC-006)
`pan-yazilim/` küçük bir STM32G071 firmware iskeletidir (gerçek STM32 deposunun yerine geçmez; komut yolunun zamanlamasını temsil eder): USART1 RX kesmesi komutu alır, 1 kHz SysTick denetim döngüsü işler, STEP pini (PA0) yükselir. `renode-latency` adaptörü ELF'i (özeti işte sabit) Renode 1.15.3'te `stm32g0.repl` ile koşturur, enjeksiyon fazını 1 ms döngü boyunca 10 noktada tarar ve en kötü gecikmeyi (50 µs adıma yuvarlanmış üst sınır) `commandLatencyComputed` olarak geri yazar.

Sonuç: en kötü gecikme 0,85 ms; PAN-006 sınırı 10 ms; PAN-VC-006 passed (pay %91,5). Derleme: `make -C pan-yazilim` (arm-none-eabi-gcc). Renode yolu: `PAYANDA_RENODE`.

Sınır: sanal zaman Renode'un komut sayımına dayanır (Cortex-M0+ 64 MHz, 48 MIPS varsayımı), çevrim doğruluklu değildir. Kapsam yazılım zamanlamasıdır; sürücü, motor ve haberleşme hattı gecikmeleri dışarıdadır. Gecikmeyi denetim döngüsü periyodu (1 ms) belirler; ölçüm cihazıyla korelasyon yapılana kadar kanıt "simülasyon" düzeyindedir.

## Firmware SIL: zamanlayıcıyla STEP üretimi
Firmware STEP pinini (PA0) TIM3 kesmesiyle, yarım adım periyodunda (yükselen+düşen kenar) trapez profille sürer: 64 kademeli hız tablosu (`tools/gen_ramp.py` üretir, bölme gerektirmez), seyir ve fren kademesi aynı tablodan. TIM2 serbest sayaç zaman damgası verir. `step_sim.py` Renode'da hareketi koşturur; adım sayısı, ilk-son adım süresi ve CPU yükü (ana döngü sayacının hareket sırasında düşüşü) okunur. Derleme: `make -C pan-yazilim MS=16 VMAX=3000`.

Ölçüm (90° = 2500 tam adım; Renode, 48 MIPS):

| Mikro adım | Seyir (tam adım/s) | Seyir STEP oranı | Adım sayısı | Süre / ideal | CPU yükü (seyir) |
|---|---|---|---|---|---|
| 1/4 | 4000 | 16 kHz | 10000 / 10000 | 678,3 / 679,0 ms | %1,5 |
| 1/16 | 4000 | 64 kHz | 40000 / 40000 | 678,1 / 679,5 ms | %6,2 |
| 1/16 | 6000 | 96 kHz | 40000 / 40000 | 500,7 / 502,0 ms | %9,2 |
| 1/32 | 4000 | 128 kHz | 80000 / 80000 | 677,1 / 679,6 ms | %12,3 |
| 1/32 | 6000 | 192 kHz | 80000 / 80000 | 500,7 / 503,2 ms | %18,5 |

Sonuç: zamanlayıcı tabanlı üretim, dönüşün gerektirdiği oranı (24 V'ta ≈ 4000 tam adım/s) adım kaybetmeden ve CPU'yu zorlamadan verir; yük adım oranıyla doğrusaldır (≈ 1 µs / mikro adım). Gerçek çekirdekte kesme giriş/çıkış yükü Renode komut sayımında yok; yükü yaklaşık 2 katı varsaymak makul (1/16, 4000'de ≈ %12). Renode zamanlayıcı saati 10 MHz varsayar; betikler `Frequency` ile 64 MHz'e ayarlar. Renode zamanlayıcısının ARR yazımını yükleme tamponsuz ele alması gerçek donanımdan farklı olabilir (süre ideale göre %0,2–0,4 hızlı çıkıyor).

**Komut gecikmesine etkisi:** ilk kenar artık başlangıç yarım periyodundan (≈ 104 µs) sonra gelir; PAN-VC-006 en kötü gecikme 0,85 → 0,95 ms (hâlâ passed, pay %90,5). Modeldeki `commandLatencyComputed` ve kanıt yeni ELF için yenilendi. ELF değişimi etki analizinde henüz izlenmediği için bu yenileme elle tetiklendi.

**PAN-008 / PAN-VC-008 (`renode-step`):** türetilmiş gereksinim; CPU yükü ≤ %50. Adaptör ELF içindeki yapılandırmayı (`trace_cfg`) işteki model girdileriyle (`microstep`, `stepCruiseRate`, `stepStartRate`, `stepAccelMs`) karşılaştırır; uyumsuzsa iş `failed` biter, modele kanıt yazılmaz. Adımlar eksiksiz üretilmeli, süre idealin %5'i içinde olmalı. Çıktı `stepCpuLoad` = Renode ölçümü × 2 (kesme giriş/çıkış payı, VARSAYIM). Sonuç: %9,2 (ölçüm %4,6), passed, pay %81,6.

## Dönüş süresi: FMU + FMPy (PAN-002 / PAN-VC-002)
`pan-simulasyon/src/slew.py` adım motoru + dişli + faydalı yük için tek serbestlik dereceli bir dönüş modelidir; `pythonfmu` ile FMI 2.0 ortak benzetim FMU'suna (`PanSlew.fmu`, `make -C pan-simulasyon`) çevrilir. `fmpy-slew` adaptörü FMU'yu (özeti işte sabit) FMPy ile koşturur; model girdileri (dişli oranı, yük kütlesi ve yarıçapı, motorun tutma torku, anma akımı, direnç, endüktans, rotor dişi, rotor eylemsizliği, sürtünme, besleme gerilimi ve sürücü payı) işte gelir. Dönüş süresi, hedefe ±0,1° ve hız ≈ 0 koşuluyla yerleşilen ilk andır.

Sonuç (ideal denetleyici, motorun fiziksel üst sınırı): 90° dönüş **0,633 s**. **Resmî sonuç açık çevrim, firmware profiliyle: 0,898 s; PAN-VC-002 passed (pay %10,2); yük açısı payı 0,673, PAN-VC-009 passed (pay %68).** Aday motor 17HS4401 (veri sayfası: 1,7 A, 1,5 Ω, 2,8 mH, 40 N·cm, 54 g·cm², 50 rotor dişi), 24 V besleme, 1:50 dişli, 2 kg yük.

**Motor modeli.** Motor torku, veri sayfası sabitlerinden hesaplanan ideal çekme eğrisiyle verilir (sinüs komütasyon, id=0): `Km = T_tut/(√2·I)`, `(ω_e·L·Iq)² + (R·Iq + Km·ω)² ≤ (k·V)²`, `Iq ≤ √2·I`, `T = Km·Iq`. Eğri 24 V'ta 600 dev/dk'da 0,32 N·m, 1000 dev/dk'da 0,125 N·m, 1500 dev/dk'da 0 verir; NEMA17 veri sayfalarındaki tipik değerlerle aynı büyüklüktedir. **Veri sayfasındaki eğri resim olduğundan sayısal okunamadı; eğri sabitlerden hesaplandı.** Gerçek sürücü (kıyıcı bozunumu, rezonans, gerilim düşümü) bu eğrinin altında kalır; `driveFactor` (k=0,9, varsayım) bu payı temsil eder. İdeal denetleyici modunda (`openLoop=0`) duyarlılık: 12 V → 1,264 s (sağlanmaz); 36 V → 0,429 s; k=0,5 → 1,137 s (sağlanmaz); dişli oranı 80 → 1,002 s (sağlanmaz).

**Açık çevrim modu (`openLoop=1`, varsayılan).** FMU, firmware'in STEP tablosunun kenar zamanlarını (gen_ramp.py ile aynı mantık: 64 kademe, 2^k adım/kademe) konum komutu olarak alır; rotor `T_çekme(w)·sin(Nr·δ)` torkuyla komutu izler (δ yük açısı), komuta göreli sönüm (`dampingRatio`, VARSAYIM). Çıktılar: `slewTime` ve `loadAngleMargin = 1 − en büyük elektriksel yük açısı/90°`. PAN-009: pay ≥ 0,4 (en büyük yük açısı ≤ 54°; 0,4 benim seçtiğim tasarım payıdır, onayına açık).

| Seyir (tam adım/s) | Süre | Yük açısı payı | PAN-002 | PAN-009 |
|---|---|---|---|---|
| 2500 | 1,036 s | 0,69 | failed | passed |
| **3000 (varsayılan)** | **0,898 s** | **0,67** | passed (%10) | passed |
| 3300 | 0,819 s | 0,54 | passed (%18) | passed |
| 3500 | 0,774 s | 0,43 | passed (%23) | passed (sınırda) |
| 4000 | 0,681 s | −0,19 | passed | failed (çekme sınırı aşıldı) |

| Değişiklik | Dönüş süresi |
|---|---|
| Taban (24 V, k=0,9) | 0,633 s |
| Besleme 12 V | 1,264 s (sınırı aşar) |
| Besleme 36 V | 0,429 s |
| Besleme 48 V | 0,330 s |
| k = 0,8 | 0,710 s |
| k = 0,7 | 0,811 s |
| k = 0,6 | 0,945 s |
| k = 0,5 | 1,137 s (sınırı aşar) |
| Sürtünme 0,06 N·m | 0,663 s |
| Yük 4 kg | 0,640 s |
| Dişli oranı 80 (24 V) | 1,002 s (sınırı aşar) |

Bulgular: (1) Sonucu belirleyen, motorun yüksek hızdaki torkudur: tepe hız ≈ 1200 dev/dk (≈ 4000 tam adım/s), yani motorun gerilim sınırına çok yakın; yük kütlesi ve sürtünme ikincildir. (2) 12 V yetmez; 24 V sınırda değil ama payı sürücü kaybına bağlı (k ≥ ~0,55). (3) Firmware 4000 tam adım/s (mikro adımda çok daha fazla) STEP üretmek zorunda: 1 kHz'lik denetim döngüsü bunu veremez, zamanlayıcı donanımıyla üretim gerekir. Mikro adım rezonansı ve yapı esnekliği modellenmemiştir.

Araç notu: karar #10 OpenModelica öngörüyordu; Linux ikilileri bu ortamdan indirilemediği için FMU şimdilik Python (`pythonfmu`, MIT) ile üretilir. Adaptör ve sözleşme FMU biçiminden bağımsızdır; Modelica kaynağı hazır olunca aynı sözleşmeyle `Modelica` + `omc` ayrı adaptör olarak eklenir.

## Etki analizi (`impact.py`, `impact_test.py`)
İki model sürümü arasındaki farktan hangi CAD işinin, toplam işinin ve hangi doğrulama kullanımının (suspect) eskidiğini öngörür. Makine alanları (`massComputed`) fark sayılmaz. Test: 9 değişiklik senaryosunda öngörü, orkestratörün fiilen koşturduğu işlerle birebir aynı.

| Değişiklik | Yeniden koşan | Suspect |
|---|---|---|
| Gövde duvar 3→4 mm | Gövde CAD + toplam | PAN-VC-007 |
| Redüktör kütle bütçesi 0,25→0,30 | yalnız toplam | PAN-VC-007 |
| Redüktör dişli oranı | yalnız dönüş FMU'su | PAN-VC-002, PAN-VC-009 |
| Faydalı yük kütlesi 2→3 kg | yalnız dönüş FMU'su | PAN-VC-002, PAN-VC-009 |
| Motor tutma torku 0,40→0,35 | yalnız dönüş FMU'su | PAN-VC-002, PAN-VC-009 |
| Motor sönüm oranı | yalnız dönüş FMU'su | PAN-VC-002, PAN-VC-009 |
| Firmware ELF özeti değişti (yazılım deposu) | komut gecikmesi + STEP işleri | PAN-VC-006, 008 |
| STEP seyir hızı 3000→3300 | dönüş FMU'su + STEP işi (ELF uyumsuz → failed) | PAN-VC-002, 008, 009 |
| Değişiklik yok | hiçbiri | yok |

Sınır: kütle (007), dönüş süresi ve yük açısı (002, 009) ve STEP yükü (008) vakaları izlenir. Firmware ELF değişimi (PAN-VC-006) henüz izlenmiyor; ELF modelde değil depoda yaşadığı için depo bağlama/commit özeti üzerinden eklenecek.

## Kurallar
- Aynı adaptör + aynı girdi → `inputsHash` ile önbellekten; model değişmez, geri yazım idempotent.
- Bir CAD işi başarısızsa (ör. malzeme tablosunda yok) toplam hükmü **atlanır**; bütçe değerleriyle sahte kanıt üretilmez.
- Toplam işinin ne kadarının `computed` girdiden geldiği raporlanır (`hesaplanan_pay`): 1. turda %35 (yalnızca Gövde hesaplı, kalanı bütçe).
- Bağlama parametre adları küçük harfle başlar (`length`, `wall`).

## Demo sonucu (`demo_cikti.txt`)
| Duvar | Gövde | Toplam | PAN-VC-007 |
|---|---|---|---|
| 3 mm | 0,5005 kg | 1,4105 kg | passed (pay %6,0) |
| 4 mm | 0,6582 kg | 1,5682 kg | failed (pay %-4,5) |

## Sınırlar (bilinen)
- Adaptörler yerel süreç; imaj özeti = adaptör kaynağı özeti. Üretimde ağsız kapsayıcı.
- Yalnızca Gövde'nin CAD betiği var; diğer parçalar bütçe değeri. Zarf kutusu kütlede üst sınırdır.
- Orkestratör şimdilik MCP üzerinden Systemodel'e yazılıyor; sonra SysML v2 API.
- `pan-mekanik` deposu (mhlscvk/pan-mekanik) yer tutucu, oluşturulmadı.

## Sıradaki
Gerçek motor + sürücü seçimi ve sayısal çekme eğrisi; FMU'ya firmware profilini açık çevrim koşturma (adım kaybı) ve PAN-008/PAN-VC-008 kararı; firmware ELF değişiminin etki analizine eklenmesi; Modelica/OpenModelica adaptörü; sonra Dilim 1b (KiCad/KiBot, StrictDoc).

## ELF'i modelden derleme (`build_firmware=True`)
Orkestratör isteğe bağlı olarak firmware'i modeldeki STEP profiliyle (`microstep`, `stepCruiseRate`, `stepStartRate`, `stepAccelMs`) `make -B` ile derler; ELF modelle uyumsuz doğmaz. Derleme deterministiktir: profil değişmediyse ELF özeti aynı kalır ve işler önbellekten gelir. Varsayılan kapalıdır (ELF'i depodan olduğu gibi okur ve uyumsuzluğu `failed` ile yakalar). Test: `build_test.py` (seyir 3300'e çıkarılınca tam döngü: PAN-002 pay %18,1, PAN-009 yük açısı payı 0,54, PAN-008 passed).

## Etki analizi: ELF özetleri depodan
`Orchestrator.predict(eski_model, yeni_model)` firmware ELF özetlerini yazılım deposundan (bağlamadaki `format: ELF` yapıtları) kendisi okur; karşılaştırdığı eski özetler son `cycle()` sonunda `runs/elf_state.json` dosyasına kaydedilir (kayıt yoksa tüm ELF'ler değişmiş sayılır). Derleyip deponun ELF'ini değiştirmek yeterlidir; çağıranın özet taşıması gerekmez. Sınır: `build_firmware` açıkken ELF döngü içinde yeniden derlendiğinden öngörü diskteki ELF'e göre yapılır; depo commit'ine bağlama (git) henüz yok.

## Ağsız çalıştırma (ara çözüm)
Bu ortamda kapsayıcı arka plan hizmeti yok (docker istemcisi var, daemon yok) ve kayıt defterine erişim kapalı; adaptörleri gerçek imajlarda koşturmak şimdilik mümkün değil. Ara çözüm: `limits.network=false` olan her iş yeni bir ağ ad alanında (`unshare -n`, yalnız loopback) koşar (`netns_run.py`; Renode'un yerel izleme bağlantısı çalışır, dış ağ erişimi olmaz). Doğrulama: ad alanında loopback bağlantısı başarılı, dış adrese bağlantı "Network is unreachable"; tam döngü (`build_test.py`) ağsız koşuda aynı sonuçları verdi. Kapatmak için `Orchestrator(isolate_network=False)`. Sınırlar: dosya sistemi, CPU ve bellek sınırı uygulanmaz (işteki `memoryMb`/`cpu` henüz yaptırımsız); imaj özeti hâlâ adaptör kaynağının özetidir. Gerçek kapsayıcı: üretimde `docker run --network none --read-only`.

## Tasarım kararları (Muhlis'in yetkisiyle Claude verdi, 2026-12-12)
- **Seyir hızı 3200 tam adım/s** (1/16 mikro adımda 51,2 kHz STEP). Gerekçe: PAN-002 payı %15,6 (0,844 s; 3000'de %10,2), yük açısı payı 0,592 (3300'de 0,54; 3000'de 0,67). Yük açısı payı, varsayımlara (sönüm, sürtünme, sürücü payı, ideal eğri) duyarlı ve ihlali adım kaybı demek; bu yüzden hız payından çok bu pay korunur. Zaman payı varsayım değişse de yumuşak bir ihlaldir.
- **PAN-009 eşiği 0,4 (en büyük yük açısı ≤ 54°) korundu.** 3200'de sınırın %48 üstünde. Gerçek motor tablosu gelince yeniden değerlendirilir.
- Canlı model (Systemodel) ve `models/PanBasligi.sysml` 3200 ile güncellendi; tam döngü: PAN-VC-002/006/007/008/009 passed (CPU yükü %9,8).

## Firmware: DIR ve EN pinleri
`main.c` artık PA0 (STEP), PA1 (DIR, 1 = saat yönü) ve PA2 (EN, etkin-düşük varsayımı) pinlerini sürer; yazma BSRR ile yapılır, ODR'nin tamamını ezmez. Hareket başında DIR yüksek, EN düşük; hareket sonunda EN yüksek. Dokuz etki senaryosu, tam döngü (build_test) ve kart denetimi (elec_test) yeni ELF ile geçti. Yön ve etkinleştirme polaritesi sürücü çipine bağlı bir varsayımdır; gerçek sürücü seçilince doğrulanmalıdır. Canlı modeldeki hesaplanmış değerler bu ELF ile henüz yenilenmedi.
