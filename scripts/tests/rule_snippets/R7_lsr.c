void wait_tx(void) { while ((pUART0->LSR & 0x20U) == 0U) { } }
