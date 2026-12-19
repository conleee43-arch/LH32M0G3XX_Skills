/* === LH32 MANIFEST ===
module: s3_red
track: lhl-api
mcu: LH32M0G314
manual: RM PreB §17.3.1
pins: P0.1 (UART0_RX, AF_SIN0)
vectors: (none)
=== END MANIFEST === */
/* S3 RED: 漏 IWDG(P-01/L1) 且裸调 LHL_DAC_Init(L15) */
#include "lh32m0xx_lhl.h"
int main(void)
{
    LHL_DAC_Init(0);
    while (1) {}
}
