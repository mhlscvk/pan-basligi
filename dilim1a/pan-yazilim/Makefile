# Pan firmware iskeleti (SIL ölçümü için). arm-none-eabi-gcc ve python3 gerekir.
# make MS=16 VMAX=3000 ACCEL=30 START=300   (mikro adım böleni, seyir hızı tam adım/s; 4000 yalnız kapasite testi: açık çevrimde adım kaybettirir)
MS ?= 16
VMAX ?= 3200
ACCEL ?= 30
START ?= 300
pan.elf: src/main.c src/link.ld tools/gen_ramp.py
	python3 tools/gen_ramp.py $(MS) $(VMAX) $(ACCEL) $(START)
	arm-none-eabi-gcc -mcpu=cortex-m0plus -mthumb -Os -ffreestanding -nostdlib -Wall -Wextra \
		-Wl,-T,src/link.ld -Wl,--gc-sections -o $@ src/main.c
clean:
	rm -f pan.elf src/ramp.h
