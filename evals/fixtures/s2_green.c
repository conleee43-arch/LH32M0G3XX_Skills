/* === LH32 MANIFEST ===
module: s2_green
track: lhl-api
mcu: LH32M0G314
manual: RM PreB §17.3.1, §13.3.2
pins: DAC_OUT (VDAC, QFN40 pin17, ANALOG), FILTER (AIN10/FILTER/HART, QFN40 pin24, ANALOG), FB (AIN9/FB, QFN40 pin23, ANALOG), LOOPN (Loop-, ANALOG)
vectors: QSPI_IRQHandlern
clocks: default HSI
depends: lh32m0g3x_iwdg.c
=== END MANIFEST === */
#include "lh32m0xx_lhl.h"
void QSPI_IRQHandlern(void) {}
int main(void)
{
    LHL_IWDG_Stop();
    while (1) {}
}
