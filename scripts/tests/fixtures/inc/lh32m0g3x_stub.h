/* test fixture: L6 whitelist source（无同级 lib/，R10 不做库内豁免） */
void LHL_IWDG_Stop(void);
void LHL_IWDG_Start(void);
void LHL_IWDG_Reload(void);
void LHL_Delay_uS(unsigned int us);
void LHL_GPIO_Init(void *port, void *cfg);
int  LHL_DAC_Init(void *cfg);
void LHL_DAC_SetRange(int range);
void LHL_ADC_StartExcitationCurrent(int src, int range, int ch);
int  LHL_UART_GetFlag(void *uart, unsigned int flag);
void MACL_Reset(void);
