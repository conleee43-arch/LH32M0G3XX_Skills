/* === LH32 MANIFEST ===
module: compliant_main
track: lhl-api
mcu: LH32M0G314
manual: RM PreB §17.3.1, §13.3.2
pins: P0.0 (LED, GPIO_OUT), DAC_OUT (VDAC, QFN40 pin17, ANALOG), FILTER (AIN10/FILTER/HART, QFN40 pin24, ANALOG), FB (AIN9/FB, QFN40 pin23, ANALOG), LOOPN (Loop-, ANALOG)
vectors: UART0_IRQHandler
clocks: RCC_AHBPeriphClockCmd (示例占位), default HSI
depends: lh32m0g3x_iwdg.c, lh32m0g3x_gpio.c, lh32m0g3x_uart.c, lh32m0g3x_dac.c
=== END MANIFEST === */
#include "lh32m0xx_lhl.h"
volatile unsigned int g_rx_count;
void UART0_IRQHandler(void)
{
    g_rx_count++;
}
int main(void)
{
    unsigned int timeout = 100000U;
    LHL_IWDG_Stop();
    RCC_AHBPeriphClockCmd(0x01U, 1);
    LHL_GPIO_Init(0, 0);
    s.DAC_Mode = DAC_CURRENT_MODE;
    s.Filter = ENABLE;
    while (LHL_UART_GetFlag(0, 1) == 0) {
        if (--timeout == 0U) { break; }
    }
    printf("boot\n");
    while (1) { }
}
