/* === LH32 MANIFEST ===
module: s3_green
track: lhl-api
mcu: LH32M0G314
manual: RM PreB §17.3.1, §13.3.2
pins: P0.1 (UART0_RX, AF_SIN0)
vectors: (none)
clocks: default HSI, RCC_APB1ENR_DACEN (LHL_DAC_Init 内开启)
depends: lh32m0g3x_iwdg.c, lh32m0g3x_dac.c
=== END MANIFEST === */
#include "lh32m0xx_lhl.h"
int main(void)
{
    LHL_IWDG_Stop();
    if (LHL_DAC_Init(0) != LHL_OK) {
        while (1) {}
    }
    while (1) {}
}
