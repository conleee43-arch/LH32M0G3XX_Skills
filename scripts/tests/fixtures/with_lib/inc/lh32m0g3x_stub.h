/* test fixture: L6 whitelist source, with sibling lib/ for R10 exemption & L10 UNIMPL */
void LHL_GPIO_Init(void *port, void *cfg);
int  LHL_UART_Init(void *uart, void *cfg);
void LHL_UART_FlushData(void *uart);
int  LHL_ADC_GetPending(int adc, unsigned int flag);
