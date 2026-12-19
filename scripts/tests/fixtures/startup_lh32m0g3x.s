; test fixture startup (KEIL spelling)
__Vectors       DCD     __initial_sp
                DCD     Reset_Handler
                DCD     NMI_Handler
                DCD     HardFault_Handler
                DCD     SVC_Handler
                DCD     PendSV_Handler
                DCD     SysTick_Handler
                DCD     0
                DCD     PVD_IRQHandler
                DCD     UART0_IRQHandler
                DCD     QSPI_IRQHandlern
                DCD     TIM5_IRQHandler
__Vectors_End
