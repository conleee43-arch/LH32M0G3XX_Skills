/* test fixture: R10 库内豁免解析对象（inc 同级 lib/*.c） */

/* 库内自开时钟 -> LHL_GPIO_Init 豁免 R10 */
void LHL_GPIO_Init(void *port, void *cfg)
{
    RCC_AHBPeriphClockCmd(RCC_AHBENR_GPIOEN_Msk, ENABLE);
    (void)port; (void)cfg;
}

/* ClockCmd 被注释掉（仿真库 dma.c:78）-> 不豁免，R10 仍须命中 */
int LHL_UART_Init(void *uart, void *cfg)
{
    /* RCC_APB2PeriphClockCmd(RCC_APB2ENR_UART0EN_Msk, ENABLE); */
    // RCC_APB1PeriphClockCmd(RCC_APB1ENR_UART1EN_Msk, ENABLE);
    (void)uart; (void)cfg;
    return 0;
}

/* 已实现 stub（供 evals S4-RED 隔离测 L12，不触发 L6/L10） */
int LHL_ADC_GetPending(int adc, unsigned int flag)
{
    (void)adc; (void)flag;
    return 1;
}
