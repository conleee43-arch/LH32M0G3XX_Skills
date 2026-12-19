/* 有 lib 夹具时仍命中：夹具 lib 里 LHL_UART_Init 的 ClockCmd 是注释掉的 */
void cfg(void) { LHL_UART_Init(0, 0); }
