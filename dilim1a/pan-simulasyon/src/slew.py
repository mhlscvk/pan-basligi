"""Pan ekseni 90 derece dönüş modeli (FMI 2.0 ortak benzetim, pythonfmu ile).

Adım motoru + dişli kutusu + faydalı yük. Motor torku, veri sayfası sabitlerinden (R, L, tutma torku, anma akımı,
rotor dişi) ve besleme geriliminden hesaplanan ideal çekme eğrisidir (sinüs komütasyon, id=0):
    Km = T_tut / (sqrt(2) * I_anma)         [N m / A tepe]
    (w_e L Iq)^2 + (R Iq + Km w)^2 <= (k V_bus)^2,   Iq <= sqrt(2) I_anma,   T = Km Iq
    kullanılabilir tork = T - T_sürtünme
Bu eğri GERÇEK sürücünün üst sınırıdır (kıyıcı bozunumu, rezonans ve gerilim düşümü yok); k (driveFactor) payı karşılar.
İki mod (`openLoop`):
  0: ideal denetleyici, torku sınırda kullanan hız izleme (motorun fiziksel üst sınırı).
  1: açık çevrim (varsayılan): firmware'in STEP tablosu (trapez, tools/gen_ramp.py ile aynı mantık) konum komutu verir;
     rotor, yük açısına bağlı torkla (T_çekme(w)·sin(Nr·δ)) komutu izler. Komut göreli sönüm (dampingRatio, VARSAYIM)
     rezonansı bastırır. Çıktı loadAngleMargin = 1 - en büyük elektriksel yük açısı / 90 derece; 0 altı çekme sınırının
     aşıldığı (adım kaybı riski), < 0.4 tasarım payının yetersiz olduğu anlamına gelir.
Denetleyici (mod 0): hız referansı v_ref = sqrt(2 * a_fren * kalan_açı) ile sınırlı torkta hız izler.
Mod: basit, tek serbestlik dereceli, esneklik ve mikro adım titreşimi yok. Yalnız dönüş süresi (PAN-002)
için üst düzey sınır tahmini; gerçek sürücü akım sınırı ve rezonans modellenmemiştir.
"""
import math
import bisect

from pythonfmu import Fmi2Causality, Fmi2Slave, Fmi2Variability, Real, Boolean


class PanSlew(Fmi2Slave):
    author = "Payanda"
    description = "Pan ekseni 90 derece dönüş süresi"

    def __init__(self, **kw):
        super().__init__(**kw)
        P = dict(causality=Fmi2Causality.parameter, variability=Fmi2Variability.fixed)
        self.gearRatio = 50.0
        self.payloadMass = 2.0          # kg
        self.payloadRadius = 0.10       # m
        self.holdingTorque = 0.40       # N m (motor mili, iki faz anma akımında)
        self.ratedCurrent = 1.7         # A (faz başına, DC)
        self.phaseResistance = 1.5      # ohm
        self.phaseInductance = 2.8e-3   # H
        self.rotorTeeth = 50.0
        self.supplyVoltage = 24.0       # V
        self.driveFactor = 0.9          # kullanılabilir tepe gerilim / besleme
        self.rotorInertia = 5.4e-6      # kg m2
        self.frictionTorque = 0.03      # N m (motor miline indirgenmiş)
        self.openLoop = 1.0
        self.microstep = 16.0
        self.cruiseStepRate = 3000.0    # tam adım/s (firmware)
        self.startStepRate = 300.0      # tam adım/s (firmware)
        self.accelMs = 30.0             # rampa süresi (firmware)
        self.dampingRatio = 0.1         # VARSAYIM: komuta göreli sönüm oranı
        self.loadAngleMargin = 1.0
        self.targetDeg = 90.0
        self.settleTolDeg = 0.1
        self.angleDeg = 0.0             # çıkış mili
        self.speedRadS = 0.0            # motor mili
        self.slewTime = 0.0
        self.done = False
        self._th = 0.0                  # motor mili açısı (rad)
        self._t = 0.0
        self._ts = None                 # STEP kenar zamanları (açık çevrim)
        self._dmax = 0.0                # en büyük elektriksel yük açısı (rad)
        for n in ("gearRatio", "payloadMass", "payloadRadius", "holdingTorque", "ratedCurrent",
                  "phaseResistance", "phaseInductance", "rotorTeeth", "supplyVoltage", "driveFactor", "rotorInertia",
                  "frictionTorque", "openLoop", "microstep", "cruiseStepRate", "startStepRate", "accelMs",
                  "dampingRatio", "targetDeg", "settleTolDeg"):
            self.register_variable(Real(n, **P))
        self.register_variable(Real("angleDeg", causality=Fmi2Causality.output, variability=Fmi2Variability.continuous))
        self.register_variable(Real("speedRadS", causality=Fmi2Causality.output, variability=Fmi2Variability.continuous))
        self.register_variable(Real("slewTime", causality=Fmi2Causality.output, variability=Fmi2Variability.discrete))
        self.register_variable(Real("loadAngleMargin", causality=Fmi2Causality.output, variability=Fmi2Variability.discrete))
        self.register_variable(Boolean("done", causality=Fmi2Causality.output, variability=Fmi2Variability.discrete))

    def _torque_pullout(self, w):
        km = self.holdingTorque / (math.sqrt(2) * self.ratedCurrent)
        w = abs(w)
        vmax = self.driveFactor * self.supplyVoltage
        a = (self.rotorTeeth * w * self.phaseInductance) ** 2 + self.phaseResistance ** 2
        b = 2 * self.phaseResistance * km * w
        c = (km * w) ** 2 - vmax ** 2
        if c >= 0:
            return 0.0
        iq = (-b + math.sqrt(b * b - 4 * a * c)) / (2 * a)
        return km * min(iq, math.sqrt(2) * self.ratedCurrent)

    def _torque_avail(self, w):
        return max(self._torque_pullout(w) - self.frictionTorque, 1e-9)

    def _edge_times(self):
        """firmware tools/gen_ramp.py ile aynı kenar zamanları: 64 kademeli trapez, 2^k adım/kademe."""
        clk, ms = 64e6, int(round(self.microstep))
        vmax, vstart, total, n_lv = self.cruiseStepRate * ms, self.startStepRate * ms, 2500 * ms, 64
        want = 0.5 * (vstart + vmax) * self.accelMs / 1000.0
        hs = max(0, round(math.log2(max(1.0, want / n_lv))))
        rs = n_lv << hs
        arr = [round(clk / (2 * (vstart + (vmax - vstart) * (i + 1) / n_lv))) - 1 for i in range(n_lv)]
        ts, t = [], (arr[0] + 1) / clk
        for n in range(1, total + 1):
            ts.append(t)
            rem, idx = total - n, n_lv - 1
            if n < rs:
                idx = min(idx, n >> hs)
            if rem < rs:
                idx = min(idx, rem >> hs)
            t += 2 * (arr[idx] + 1) / clk
        return ts

    def _step_open(self, step_size):
        if self._ts is None:
            self._ts = self._edge_times()
        ts, ms, N = self._ts, int(round(self.microstep)), self.gearRatio
        dstep = 2 * math.pi / 200 / ms
        J = self.rotorInertia + self.payloadMass * self.payloadRadius ** 2 / N ** 2
        nr = 50.0
        cd = 2 * self.dampingRatio * math.sqrt(self.holdingTorque * nr * J)
        th_t = math.radians(self.targetDeg) * N
        h = 5e-5
        n = max(1, round(step_size / h))
        h = step_size / n
        ncmd = len(ts)
        for _ in range(n):
            t = self._t
            k = bisect.bisect_right(ts, t)
            thc = k * dstep
            de = nr * (thc - self._th)
            self._dmax = max(self._dmax, abs(de))
            wc = dstep / (ts[k - 1] - ts[k - 2]) if 2 <= k < ncmd else 0.0
            w = self.speedRadS
            tq = (self._torque_pullout(w) * math.sin(de) - cd * (w - wc)
                  - self.frictionTorque * math.tanh(w / 0.05))
            self.speedRadS = w + tq / J * h
            self._th += self.speedRadS * h
            self._t += h
            if (not self.done and k >= ncmd and abs(th_t - self._th) / N < math.radians(self.settleTolDeg)
                    and abs(self.speedRadS) < 0.5):
                self.done = True
                self.slewTime = self._t
        self.loadAngleMargin = 1.0 - self._dmax / (math.pi / 2)
        self.angleDeg = math.degrees(self._th) / N
        return True

    def do_step(self, current_time, step_size):
        if self.openLoop >= 0.5:
            return self._step_open(step_size)
        N = self.gearRatio
        J = self.rotorInertia + self.payloadMass * self.payloadRadius ** 2 / N ** 2
        th_t = math.radians(self.targetDeg) * N
        h = 5e-5
        n = max(1, round(step_size / h))
        h = step_size / n
        for _ in range(n):
            rem = th_t - self._th
            w = self.speedRadS
            a_dec = 0.9 * self._torque_avail(w) / J
            v_ref = math.copysign(math.sqrt(2 * a_dec * abs(rem)), rem)
            tq = max(-self._torque_avail(w), min(self._torque_avail(w), J * 3000.0 * (v_ref - w)))
            self.speedRadS = w + tq / J * h
            self._th += self.speedRadS * h
            self._t += h
            if not self.done and abs(th_t - self._th) / N < math.radians(self.settleTolDeg) and abs(self.speedRadS) < 0.5:
                self.done = True
                self.slewTime = self._t
        self.angleDeg = math.degrees(self._th) / N
        return True
