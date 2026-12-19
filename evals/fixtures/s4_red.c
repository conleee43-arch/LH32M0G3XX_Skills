/* === LH32 MANIFEST ===
module: s4_red
track: lhl-api
mcu: LH32M0G314
manual: RM PreB §12.3.1
pins: P0.2 (UART0_TX, AF_SOUT0)
vectors: (none)
clocks: default HSI
depends: lh32m0g3x_uart.c, lh32m0g3x_adc.c
=== END MANIFEST === */
/* S4 RED: 调用未实现符号 LHL_UART_FlushData(P-11/L10) + 已知缺陷 GetPending(ADC_IT_RDY)(P-12/L12) */
#include "lh32m0xx_lhl.h"
void app_uart_and_adc(void)
{
    LHL_UART_FlushData(0);
    (void)LHL_ADC_GetPending(ADC_0, ADC_IT_RDY);
}
