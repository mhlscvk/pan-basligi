#!/usr/bin/env python3
"""Trapez hız profili tablosu üretir (src/ramp.h). Bölme gerektirmez: firmware yalnız tablodan okur.

Kullanım: gen_ramp.py MS VMAX_FULL [ACCEL_MS] [START_FULL]   (varsayılan 30 ms, 300 tam adım/s)
  MS          mikro adım bölenı (1,2,4,8,16,32)
  VMAX_FULL   seyir hızı, tam adım/s (dönüş için 90 derece = 2500 tam adım, 1:50 dişli)
Zamanlayıcı yarım periyotta kesme verir (STEP yükselen ve düşen kenar), böylece darbe genişliği
adım periyodunun yarısıdır.
"""
import sys

CLK = 64_000_000
FULL_STEPS = 2500            # 90 derece çıkış / 1:50 dişli / 1,8 derece
ms = int(sys.argv[1])
vmax = float(sys.argv[2]) * ms          # mikro adım/s
accel_ms = float(sys.argv[3]) if len(sys.argv) > 3 else 30.0
vstart = (float(sys.argv[4]) if len(sys.argv) > 4 else 300.0) * ms
total = FULL_STEPS * ms
RAMP_N = 64
# rampa adım sayısı ~ ortalama hız * süre; kademe başına adım 2'nin kuvveti
want = 0.5 * (vstart + vmax) * accel_ms / 1000.0
hold_shift = max(0, round(__import__("math").log2(max(1.0, want / RAMP_N))))
ramp_steps = RAMP_N << hold_shift
if 2 * ramp_steps > total:
    raise SystemExit("rampa toplam adımdan uzun")
arr = []
for i in range(RAMP_N):
    f = vstart + (vmax - vstart) * (i + 1) / RAMP_N
    v = round(CLK / (2 * f)) - 1
    if not 1 <= v <= 0xFFFF:
        raise SystemExit(f"ARR {v} 16 bit dışında (f={f:.0f})")
    arr.append(v)
# ideal süre (kenar periyotlarının toplamı)
t = 0.0
for n in range(1, total + 1):
    rem = total - n
    idx = RAMP_N - 1
    if n < ramp_steps:
        idx = min(idx, n >> hold_shift)
    if rem < ramp_steps:
        idx = min(idx, rem >> hold_shift)
    t += 2 * (arr[idx] + 1) / CLK
print(f"MS={ms} vmax={vmax:.0f} ustep/s rampa={ramp_steps} adım (kademe {1 << hold_shift}) ideal süre={t * 1e3:.2f} ms",
      file=sys.stderr)
with open("src/ramp.h", "w") as f:
    f.write("/* gen_ramp.py üretti; elle düzenlemeyin. */\n")
    f.write(f"#define MS {ms}\n#define TOTAL_USTEPS {total}u\n#define RAMP_N {RAMP_N}\n")
    f.write(f"#define HOLD_SHIFT {hold_shift}\n#define RAMP_STEPS {ramp_steps}u\n")
    f.write(f"#define IDEAL_TIME_US {round(t * 1e6)}u\n")
    # SIL'in okuduğu yapılandırma: MS, seyir, başlangıç (tam adım/s), rampa süresi (ms), toplam mikro adım, ideal süre (us)
    f.write(f"__attribute__((used)) const uint32_t trace_cfg[6] = {{{ms}u, {round(vmax / ms)}u, {round(vstart / ms)}u, "
            f"{round(accel_ms)}u, {total}u, {round(t * 1e6)}u}};\n")
    f.write("static const uint16_t ramp[RAMP_N] = {" + ",".join(map(str, arr)) + "};\n")
