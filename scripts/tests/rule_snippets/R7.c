void wait_ready(void) { while (LHL_UART_GetFlag(0, 1) == 0) { } }
