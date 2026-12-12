/* Pan başlığı firmware iskeleti (STM32G071, yalnız SIL ölçümü için).
 * Gerçek STM32G071 deposunun yerine geçmez; komut yolunu ve STEP üretimini temsil eder:
 *   USART1 RX kesmesi komutu alır -> 1 kHz SysTick denetim döngüsü hareketi başlatır ->
 *   TIM3 kesmesi (yarım adım periyodunda) STEP pinini (PA0) tabloyla verilen trapez profille sürer.
 * Gecikme = komutun alınmasından STEP pininin ilk yükselişine kadar geçen süre (PAN-006).
 * STEP oranı ve adım sayısı doğrulaması (PAN-VC-008 adayı): izleme değişkenleri trace_* RAM'dedir.
 */
#include <stdint.h>
#include "ramp.h"
#define REG(a) (*(volatile uint32_t *)(a))
#define USART1 0x40013800u
#define USART_CR1 REG(USART1 + 0x00)
#define USART_ISR REG(USART1 + 0x1C)
#define USART_RDR REG(USART1 + 0x24)
#define GPIOA 0x50000000u
#define GPIOA_MODER REG(GPIOA + 0x00)
#define GPIOA_ODR REG(GPIOA + 0x14)
#define GPIOA_BSRR REG(GPIOA + 0x18)
#define PIN_STEP 0u   /* PA0 (pins.yaml) */
#define PIN_DIR  1u   /* PA1: 1 = saat yönü */
#define PIN_EN   2u   /* PA2: sürücüde etkin-düşük varsayımı */
#define TIM2 0x40000000u                   /* serbest sayaç: zaman damgası (64 MHz) */
#define TIM3 0x40000400u                   /* STEP üretimi */
#define TIM_CR1(b) REG((b) + 0x00)
#define TIM_DIER(b) REG((b) + 0x0C)
#define TIM_SR(b) REG((b) + 0x10)
#define TIM_EGR(b) REG((b) + 0x14)
#define TIM_CNT(b) REG((b) + 0x24)
#define TIM_PSC(b) REG((b) + 0x28)
#define TIM_ARR(b) REG((b) + 0x2C)
#define SYST_CSR REG(0xE000E010u)
#define SYST_RVR REG(0xE000E014u)
#define NVIC_ISER REG(0xE000E100u)
#define CPU_HZ 64000000u
#define CMD_MOVE 'M'

static volatile uint8_t cmd_pending;
static volatile uint32_t ticks;
/* İzleme (SIL okur) */
volatile uint32_t trace_steps;      /* üretilen yükselen kenar sayısı = adım */
volatile uint32_t trace_t_first;    /* ilk adımın TIM2 damgası */
volatile uint32_t trace_t_last;     /* son adımın bitiş damgası */
volatile uint32_t trace_done;
volatile uint32_t trace_idle;       /* ana döngü sayacı: CPU yükü için */
volatile uint32_t trace_missed;     /* kesme gecikmesi nedeniyle kaçan güncelleme */
static volatile uint32_t phase;

void USART1_IRQHandler(void) {
    if (USART_ISR & (1u << 5)) {           /* RXNE */
        if ((uint8_t)USART_RDR == CMD_MOVE) cmd_pending = 1;
    }
}

static void start_move(void) {
    trace_steps = 0; trace_done = 0; phase = 0;
    GPIOA_BSRR = (1u << PIN_DIR) | (1u << (PIN_EN + 16u));   /* yön saat yönü, sürücü etkin */
    TIM_ARR(TIM3) = ramp[0];
    TIM_CNT(TIM3) = 0;
    TIM_SR(TIM3) = 0;
    TIM_CR1(TIM3) = 1u;                     /* CEN */
}

/* Her kesme bir kenar: çift kenarda STEP yükselir (adım), tek kenarda düşer. */
void TIM3_IRQHandler(void) {
    TIM_SR(TIM3) = 0;
    if (!phase) {
        phase = 1;
        GPIOA_BSRR = 1u << PIN_STEP;
        uint32_t n = ++trace_steps;
        if (n == 1) trace_t_first = TIM_CNT(TIM2);
        uint32_t rem = TOTAL_USTEPS - n, idx = RAMP_N - 1;
        if (n < RAMP_STEPS && (n >> HOLD_SHIFT) < idx) idx = n >> HOLD_SHIFT;
        if (rem < RAMP_STEPS && (rem >> HOLD_SHIFT) < idx) idx = rem >> HOLD_SHIFT;
        TIM_ARR(TIM3) = ramp[idx];
    } else {
        phase = 0;
        GPIOA_BSRR = 1u << (PIN_STEP + 16u);
        if (trace_steps >= TOTAL_USTEPS) {
            TIM_CR1(TIM3) = 0;
            GPIOA_BSRR = 1u << PIN_EN;               /* hareket bitti: sürücü devre dışı */
            trace_t_last = TIM_CNT(TIM2);
            trace_done = 1;
        }
    }
}

void SysTick_Handler(void) {               /* 1 kHz denetim döngüsü */
    ticks++;
    if (cmd_pending) {
        cmd_pending = 0;
        start_move();
    }
}

int main(void) {
    GPIOA_BSRR = 1u << PIN_EN;               /* açılışta sürücü devre dışı */
    GPIOA_MODER = (GPIOA_MODER & ~0x3Fu) | 0x15u; /* PA0, PA1, PA2 çıkış */
    USART_CR1 = (1u << 0) | (1u << 2) | (1u << 5); /* UE | RE | RXNEIE */
    TIM_PSC(TIM2) = 0; TIM_ARR(TIM2) = 0xFFFFFFFFu; TIM_CR1(TIM2) = 1u;   /* zaman damgası */
    TIM_PSC(TIM3) = 0; TIM_DIER(TIM3) = 1u;                              /* UIE */
    NVIC_ISER = (1u << 27) | (1u << 16);    /* USART1, TIM3_TIM4 */
    SYST_RVR = CPU_HZ / 1000u - 1u;
    SYST_CSR = 7u;                          /* ENABLE | TICKINT | CLKSOURCE */
    for (;;) trace_idle++;                  /* boşta sayacı (wfi yok: yük ölçümü) */
}

extern uint32_t _estack;
void Reset_Handler(void) { main(); }
void Default_Handler(void) { for (;;); }
__attribute__((section(".vectors"), used))
void (*const vectors[48])(void) = {
    (void (*)(void))&_estack, Reset_Handler, Default_Handler, Default_Handler,
    0, 0, 0, 0, 0, 0, 0, Default_Handler, 0, 0, Default_Handler, SysTick_Handler,
    [16 ... 31] = Default_Handler, [32] = TIM3_IRQHandler, [33 ... 42] = Default_Handler, [43] = USART1_IRQHandler, [44 ... 47] = Default_Handler,
};
