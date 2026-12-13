/*
 * Örnek ürün: Tek eksenli motorlu yönlendirme ünitesi (pan başlığı)
 * Açık kaynak platform MVP'si (Faz 0): gereksinim -> fonksiyon -> mimari ->
 * plm Item / E-BOM -> doğrulama vakaları.
 * Değerler bütçedir; hesaplanan ve ölçülen değerler sim/test tarafından yazılacak.
 */
package PanBasligiModel {
    private import PayandaCore::*;
    private import ISQ::*;
    private import SI::*;
    private import ScalarValues::*;

    /* --- Gereksinimler --- */

    requirement def <'PAN-001'> RepeatabilityReq {
        doc /* Konumlama tekrarlanabilirliği ±0,1° veya daha iyi olmalıdır. */
        subject target : PanUnit;
        require constraint { target.repeatabilityDeg <= 0.1 }
    }

    requirement def <'PAN-002'> SlewTimeReq {
        doc /* 2 kg faydalı yükle 90° dönüş en fazla 1,0 s'de tamamlanmalıdır. */
        subject target : PanUnit;
        require constraint { target.slewTime90 <= 1.0 [s] }
    }

    requirement def <'PAN-003'> ThermalReq {
        doc /* Ünite -20 ile +55 °C arasında çalışmalı; sürücü bileşen sıcaklığı 85 °C'yi aşmamalıdır. */
        subject target : SurucuKart;
        require constraint { target.maxComponentTempC <= 85.0 }
    }

    requirement def <'PAN-004'> StiffnessReq {
        doc /* Gövdenin ilk doğal frekansı en az 80 Hz olmalıdır. */
        subject target : Govde;
        require constraint { target.firstNaturalFrequency >= 80 [Hz] }
    }

    requirement def <'PAN-005'> PowerReq {
        doc /* 24 V DC beslemede ortalama güç tüketimi en fazla 15 W olmalıdır. */
        subject target : PanUnit;
        require constraint { target.powerBudget <= 15 [W] }
    }

    requirement def <'PAN-006'> LatencyReq {
        doc /* Komut alımı ile hareket başlangıcı arasındaki gecikme en fazla 10 ms olmalıdır. */
        subject target : PanFirmware;
        require constraint { target.commandLatency <= 0.010 [s] }
    }

    requirement def <'PAN-007'> MassReq {
        doc /* Ünitenin toplam kütlesi 1,5 kg'ı geçmemelidir. */
        subject target : PanUnit;
        require constraint { target.massBudget <= 1.5 [kg] }
    }

    requirement def <'PAN-008'> StepGenerationReq {
        doc /* Firmware, 90° dönüşün STEP profilini (zamanlayıcıyla, 1/16 mikro adımda) eksiksiz üretmeli; CPU yükü %50'yi aşmamalıdır. Türetilmiş gereksinim (PAN-002). */
        subject target : PanFirmware;
        require constraint { target.stepCpuLoad <= 0.5 }
    }

    requirement def <'PAN-009'> LoadAngleReq {
        doc /* Açık çevrim dönüşte motor yük açısı payı en az %40 olmalıdır (en büyük elektriksel yük açısı ≤ 54°); adım kaybı olmamalıdır. Türetilmiş gereksinim (PAN-002). */
        subject target : PanUnit;
        require constraint { target.loadAngleMargin >= 0.4 }
    }

    requirement def <'PAN-010'> BoardConsistencyReq {
        doc /* Sürücü kartının şeması, parça listesi ve kart dış hattı modelle ve firmware pin haritasıyla tutarlı olmalıdır (uyumsuzluk sayısı 0). */
        subject target : SurucuKart;
        require constraint { target.boardMismatch <= 0 }
    }

    requirement repeatability : RepeatabilityReq;
    requirement slewTime : SlewTimeReq;
    requirement thermal : ThermalReq;
    requirement stiffness : StiffnessReq;
    requirement power : PowerReq;
    requirement latency : LatencyReq;
    requirement panKutleSarti : MassReq;
    requirement stepGeneration : StepGenerationReq;
    requirement loadAngle : LoadAngleReq;
    requirement boardConsistency : BoardConsistencyReq;

    /* --- Fonksiyonlar --- */

    action def KomutAl;
    action def KonumAlgila;
    action def KontrolHesapla;
    action def MotoruSur;
    action def YukuDondur;
    action def IcBilesenleriKoru;

    action komutAl : KomutAl;
    action konumAlgila : KonumAlgila;
    action kontrolHesapla : KontrolHesapla;
    action motoruSur : MotoruSur;
    action yukuDondur : YukuDondur;
    action icBilesenleriKoru : IcBilesenleriKoru;

    /* --- Arayüzler --- */

    port def GucGirisi {
        attribute nominalVoltage : ElectricPotentialValue;
    }

    port def SeriHaberlesme {
        attribute protocol : String;
        attribute baudRate : Real;
    }

    port def MotorFazi {
        attribute phaseCurrent : ElectricCurrentValue;
    }

    /* --- Parça tanımları (plm Item'ları) --- */

    part def PanUnit {
        @PayandaItem { partNumber = "PYD-PAN-0001"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute massBudget : MassValue = 1.5 [kg];
        attribute powerBudget : PowerValue = 15 [W];
        attribute payloadMass : MassValue = 2.0 [kg];
        attribute payloadRadiusMm : LengthValue = 100 [mm];   // varsayım: yükün dönme eksenine eşdeğer yarıçapı
        attribute slewTime90 : DurationValue;
        attribute loadAngleMargin : Real;
        attribute repeatabilityDeg : Real;
        port guc : GucGirisi;
        port haberlesme : SeriHaberlesme;
        part govde : Govde;
        part donerTabla : DonerTabla;
        part reduktor : Reduktor;
        part motor : AdimMotoru;
        part surucuKart : SurucuKart;
        part firmware : PanFirmware;
        part rulman : Rulman[2];
        part konnektor : PanKonnektor[2];
        connect surucuKart.motorCikis to motor.sargi;
    }

    part def Govde :> MekanikParca {
        @PayandaItem { partNumber = "PYD-PAN-0010"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute massBudget : MassValue = 0.55 [kg];
        attribute envelopeLength : LengthValue = 140 [mm];
        attribute envelopeWidth : LengthValue = 140 [mm];
        attribute envelopeHeight : LengthValue = 80 [mm];
        attribute wallThickness : LengthValue = 3 [mm];
        attribute material : String = "Aluminum";
        attribute firstNaturalFrequency : FrequencyValue;
    }

    part def DonerTabla :> MekanikParca {
        @PayandaItem { partNumber = "PYD-PAN-0011"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute massBudget : MassValue = 0.20 [kg];
        attribute envelopeLength : LengthValue = 120 [mm];
        attribute envelopeWidth : LengthValue = 120 [mm];
        attribute envelopeHeight : LengthValue = 12 [mm];
        attribute material : String = "Aluminum";
    }

    part def Reduktor :> MekanikParca {
        @PayandaItem { partNumber = "PYD-PAN-0012"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute massBudget : MassValue = 0.25 [kg];
        attribute gearRatio : Real = 50.0;     // 1:50
        attribute backlashDeg : Real = 0.05;   // derece, çıkış milinde
        attribute envelopeLength : LengthValue = 60 [mm];
        attribute envelopeWidth : LengthValue = 60 [mm];
        attribute envelopeHeight : LengthValue = 40 [mm];
        attribute material : String = "Steel";
    }

    part def AdimMotoru {
        @PayandaItem { partNumber = "PYD-PAN-0020"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute massBudget : MassValue = 0.28 [kg];
        attribute stepAngleDeg : Real = 1.8;   // derece
        attribute ratedCurrent : ElectricCurrentValue = 1.7 [A];
        // Aday motor 17HS4401 (veri sayfası değerleri: 1,7 A, 1,5 ohm, 2,8 mH, 40 N·cm, 54 g·cm²); henüz seçilmiş motor değil
        attribute holdingTorqueNm : Real = 0.40;      // N·m, tutma torku (veri sayfası)
        attribute rotorInertiaGcm2 : Real = 54;       // g·cm², rotor eylemsizliği (veri sayfası)
        attribute phaseResistanceOhm : Real = 1.5;    // ohm/faz (veri sayfası)
        attribute phaseInductanceMh : Real = 2.8;     // mH/faz (veri sayfası)
        attribute rotorTeeth : Real = 50;             // 1,8 derece adım açısından
        attribute frictionTorqueNm : Real = 0.03;     // N·m, motor miline indirgenmiş sürtünme (VARSAYIM)
        attribute dampingRatio : Real = 0.1;          // komuta göreli sönüm oranı (VARSAYIM; rezonans bastırma)
        port sargi : ~MotorFazi;
    }

    part def SurucuKart :> ElektronikKart {
        @PayandaItem { partNumber = "PYD-PAN-0030"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute massBudget : MassValue = 0.06 [kg];
        attribute envelopeLength : LengthValue = 60 [mm];
        attribute envelopeWidth : LengthValue = 50 [mm];
        attribute envelopeHeight : LengthValue = 15 [mm];
        attribute powerBudget : PowerValue = 3 [W];
        attribute layerCount : Natural = 4;
        attribute maxComponentTempC : Real;    // °C, termal analiz/test yazar
        attribute boardMismatch : Real;        // kart-model-firmware tutarsızlık sayısı, kicad-check yazar
        attribute supplyVoltageV : Real = 24;          // V, motor besleme gerilimi (tasarım kararı)
        attribute driveVoltageFactor : Real = 0.9;     // kullanılabilir tepe gerilim / besleme (VARSAYIM: sürücü kaybı payı)
        port motorCikis : MotorFazi;
        part mcu : PanMikrodenetleyici;
        part motorSurucu : MotorSurucuEntegre;
        part enkoder : ManyetikEnkoder;
        part sicaklikSensoru : SicaklikSensoru;
    }

    part def PanFirmware :> YazilimBileseni {
        @PayandaItem { partNumber = "PYD-PAN-0040"; revision = "A"; lifecycle = LifecycleState::draft; }
        // Çalıştığı işlemci: allocate unit.firmware to unit.surucuKart.mcu
        attribute flashBudget = 65536; // bayt
        attribute ramBudget = 16384;   // bayt
        attribute targetProcessor : String = "STM32G071";
        attribute commandLatency : DurationValue;
        // Zamanlayıcıyla STEP üretimi: pan-yazilim deposundaki derleme parametreleriyle aynı olmalı (make MS= VMAX= ACCEL= START=)
        attribute microstep : Real = 16;
        attribute stepCruiseRate : Real = 3200;       // tam adım/s, seyir
        attribute stepStartRate : Real = 300;         // tam adım/s, başlangıç
        attribute stepAccelMs : Real = 30;            // ms, rampa süresi
        attribute stepCpuLoad : Real;
    }

    part def PanMikrodenetleyici {
        @PayandaItem { partNumber = "PYD-PAN-0031"; revision = "A"; lifecycle = LifecycleState::draft; }
    }

    part def MotorSurucuEntegre {
        @PayandaItem { partNumber = "PYD-PAN-0032"; revision = "A"; lifecycle = LifecycleState::draft; }
    }

    part def ManyetikEnkoder {
        @PayandaItem { partNumber = "PYD-PAN-0033"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute resolutionBits : Natural = 12;
    }

    part def SicaklikSensoru {
        @PayandaItem { partNumber = "PYD-PAN-0034"; revision = "A"; lifecycle = LifecycleState::draft; }
    }

    part def Rulman {
        @PayandaItem { partNumber = "PYD-PAN-0050"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute massBudget : MassValue = 0.04 [kg];
    }

    part def PanKonnektor {
        @PayandaItem { partNumber = "PYD-PAN-0051"; revision = "A"; lifecycle = LifecycleState::draft; }
        attribute massBudget : MassValue = 0.02 [kg];
    }

    /* --- Sistem bağlamı, izlenebilirlik ve tahsis --- */

    part unit : PanUnit;

    satisfy repeatability by unit;
    satisfy slewTime by unit;
    satisfy thermal by unit.surucuKart;
    satisfy stiffness by unit.govde;
    satisfy power by unit;
    satisfy latency by unit.firmware;
    satisfy panKutleSarti by unit;
    satisfy stepGeneration by unit.firmware;
    satisfy loadAngle by unit;
    satisfy boardConsistency by unit.surucuKart;

    allocate komutAl to unit.firmware;
    allocate konumAlgila to unit.surucuKart.enkoder;
    allocate kontrolHesapla to unit.firmware;
    allocate motoruSur to unit.surucuKart.motorSurucu;
    allocate yukuDondur to unit.reduktor;
    allocate icBilesenleriKoru to unit.govde;
    allocate unit.firmware to unit.surucuKart.mcu;

    /* --- Doğrulama vakaları (hükümler sim/test tarafından Evidence olarak yazılır) --- */

    verification def <'PAN-VC-002'> DonusSuresiDogrulama {
        doc /* Tesis FMU'su + Renode SIL ile 90° adım yanıtı; fiziksel adım yanıtı testiyle korelasyon. */
        subject target : PanUnit;
        objective { verify slewTime; }
    }

    verification def <'PAN-VC-004'> ModalDogrulama {
        doc /* CalculiX modal analizi; çekiç vuruşu modal testiyle korelasyon. */
        subject target : Govde;
        objective { verify stiffness; }
    }

    verification def <'PAN-VC-006'> KomutGecikmesiDogrulama {
        doc /* Renode SIL: komut alımından hareket başlangıcına (STEP) gecikme; ölçüm cihazı ile korelasyon. */
        subject target : PanFirmware;
        objective { verify latency; }
    }

    verification def <'PAN-VC-007'> KutleDogrulama {
        doc /* build123d/FreeCAD kütle hesabı; tartımla doğrulama. */
        subject target : PanUnit;
        objective { verify panKutleSarti; }
    }

    verification def <'PAN-VC-008'> StepUretimiDogrulama {
        doc /* Renode SIL: STEP tabloyla eksiksiz üretilir, hareket süresi ideale yakındır, CPU yükü sınırın altındadır. */
        subject target : PanFirmware;
        objective { verify stepGeneration; }
    }

    verification def <'PAN-VC-009'> YukAcisiDogrulama {
        doc /* FMU açık çevrim: firmware STEP profilinde motorun yük açısı payı; fiziksel adım yanıtı ve enkoder testiyle korelasyon. */
        subject target : PanUnit;
        objective { verify loadAngle; }
    }

    verification def <'PAN-VC-010'> KartTutarliligiDogrulama {
        doc /* KiCad şemasından netlist, firmware pin haritası ve model parça listesiyle karşılaştırma; kart dış hattı zarfla karşılaştırma. */
        subject target : SurucuKart;
        objective { verify boardConsistency; }
    }

    verification donusSuresiDogrulama : DonusSuresiDogrulama;
    verification modalDogrulama : ModalDogrulama;
    verification komutGecikmesiDogrulama : KomutGecikmesiDogrulama;
    verification kutleDogrulama : KutleDogrulama;
    verification stepUretimiDogrulama : StepUretimiDogrulama;
    verification yukAcisiDogrulama : YukAcisiDogrulama;
    verification kartTutarliligiDogrulama : KartTutarliligiDogrulama;
}
