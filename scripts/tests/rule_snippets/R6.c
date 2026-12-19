volatile unsigned int g_flag;
void UART0_IRQHandler(void) { while (g_flag) { } }
