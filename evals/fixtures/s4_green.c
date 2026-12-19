/* === LH32 MANIFEST ===
module: s4_green
track: lhl-api
mcu: LH32M0G314
manual: RM PreB §12.3.1
pins: P0.2 (UART0_TX, AF_SOUT0)
vectors: (none)
clocks: default HSI
depends: lh32m0g3x_uart.c
=== END MANIFEST === */
#include "lh32m0xx_lhl.h"
void app_uart_and_adc(void)
{
    unsigned int timeout = 1000U;
    while (LHL_UART_GetFlag(0, 1) == 0) {
        if (--timeout == 0U) { break; }
    }
}
