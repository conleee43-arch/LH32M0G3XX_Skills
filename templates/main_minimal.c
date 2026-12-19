/******************************************************************************
 * 模板：main_minimal.c —— LH32M0G3XX 最小工程骨架（LED 心跳 + UART0 printf）
 ******************************************************************************
 * 抽取出处（逐段对应，可回源核对）：
 *   - 整体结构、SystemClock_Config（4MHz 变体）、GPIO_Config、UART0_Config：
 *     LH32M0G-DAC-VOUT/Example/LH32M0G3x/Template_Minimal/main.c（原样抽取）
 *   - IWDG 首行处理与注释：同上文件 main() 首行（三工程同款范式）
 * 改写点：模板化处理——加 LH32 MANIFEST 块、业务占位符 @@ ... @@；
 *   LHL_UART_PRINTF 须在例程配置入口头 lh32m0xx_lhl.h（或编译宏 -D）中定义；
 *   原例程函数体仅按纪律补齐 LHL_UART_Init 返回值检查，其余未改动。
 * 使用：复制到目标工程 Example 目录改名 main.c，按 @@ @@ 填业务；
 *   时钟如需 16MHz 见 references/clock-rcc.md 变体 B。
 * 编码：UTF-8 无 BOM（与厂商文件头口径一致）。
 ******************************************************************************/

/* === LH32 MANIFEST ===
module: main_minimal
track: lhl-api
mcu: LH32M0G314
manual: RM PreB §17.3.1, §4, §20
pins: P0.0 (LED, GPIO_OUT), P0.1 (UART0_RX, AF_SIN0), P0.2 (UART0_TX, AF_SOUT0)
vectors: (none)
clocks: RCC_SYSCLK_SRC_HSI_DIV2, RCC_SYSCLK_DIV4
regdirect: (none)
depends: lh32m0g3x_iwdg.c, lh32m0g3x_rcc.c, lh32m0g3x_gpio.c, lh32m0g3x_uart.c, lh32m0g3x_lhl.c
=== END MANIFEST === */

/* Includes ------------------------------------------------------------------*/
#include "lh32m0xx_lhl.h"

/* printf 经独立编译单元 lh32m0g3x_lhl.c 的 fputc 重定向至 UART0：
 * 必须在例程配置入口头 lh32m0xx_lhl.h（或编译器 -D 宏）中定义 LHL_UART_PRINTF（例如 pUART0），
 * 并勾选 Keil MicroLIB。写在 .c 内且置于 include 之后对 lhl.c 无效。 */

/* Private define ------------------------------------------------------------*/
#define TEMPLATE_LED_PORT             pGPIO0
#define TEMPLATE_LED_PIN              GPIO_PIN_0
#define TEMPLATE_UART_PORT            pGPIO0
#define TEMPLATE_UART_RX_PIN          GPIO_PIN_1
#define TEMPLATE_UART_TX_PIN          GPIO_PIN_2
#define TEMPLATE_HEARTBEAT_PERIOD_US  1000000UL

/* Private declaration -------------------------------------------------------*/
void SystemClock_Config(void);
void GPIO_Config(void);
void UART0_Config(void);

/* Private variable ----------------------------------------------------------*/
static volatile uint32_t s_init_fault_code = 0U; /* 故障码（供调试器查看）：1U = UART0_Init 失败 */

/* Functions -----------------------------------------------------------------*/
int main(void)
{
    uint32_t heartbeat = 0U;

    /* 上电后IWDG默认开启，若无处理约20秒后复位（RM §17.3.1） */
    LHL_IWDG_Stop();

    /* 1. 配置系统时钟到4MHz，给GPIO/UART提供稳定时钟 */
    SystemClock_Config();

    /* 2. 配置模板默认的LED输出引脚 */
    GPIO_Config();

    /* 3. 配置UART0，并把printf输出重定向到串口 */
    UART0_Config();

    printf("\r\nTemplate_Minimal booted.\r\n");
    printf("LED=P0.0, UART0_TX=P0.2, UART0_RX=P0.1, HCLK=4MHz\r\n");

    /*@@ 业务初始化：在此处加外设 Init（先落引脚分配表，见 SKILL.md 工作流程第 2 步）@@*/

    while(1)
    {
        LHL_Delay_uS(TEMPLATE_HEARTBEAT_PERIOD_US);
        LHL_GPIO_TogglePin(TEMPLATE_LED_PORT, TEMPLATE_LED_PIN);

        heartbeat++;
        printf("Heartbeat %lu\r\n", (unsigned long)heartbeat);

        /*@@ 业务主循环：在此处加采集/控制逻辑（硬件等待必须带超时，见硬约束 7）@@*/
    }
}

/* 使用内部HSI时钟，将HCLK/APB时钟统一配置到4MHz */
void SystemClock_Config(void)
{
    RCC_ClockInitTypeDef Clock_InitStructure;

    Clock_InitStructure.SYSCLKSource   = RCC_SYSCLK_SRC_HSI_DIV2; /* 32MHz HSI / 2 = 16MHz */
    Clock_InitStructure.AHBCLKDivider  = RCC_SYSCLK_DIV4;         /* HCLK = 16MHz / 4 = 4MHz */
    Clock_InitStructure.APB1CLKDivider = RCC_HCLK_DIV1;           /* PCLK1 = HCLK = 4MHz */
    Clock_InitStructure.APB2CLKDivider = RCC_HCLK_DIV1;           /* PCLK2 = HCLK = 4MHz */

    if (LHL_RCC_ClockConfig(&Clock_InitStructure, LHL_NRM_TIMEOUT) != LHL_OK)
    {
        while(1)
        {
        }
    }
}

/* 配置模板默认LED引脚：P0.0（移植到目标板前先核对原理图，避免与 LHE2700 CD 等外设输出脚对打，见 P-10） */
void GPIO_Config(void)
{
    GPIO_InitTypeDef GPIO_InitStructure;

    GPIO_InitStructure.Pin            = TEMPLATE_LED_PIN;
    GPIO_InitStructure.Mode           = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStructure.Current        = GPIO_CURRENT_4mA;
    GPIO_InitStructure.Pull           = GPIO_NOPULL;
    GPIO_InitStructure.SchmittTrigger = DISABLE;
    GPIO_InitStructure.Alternate      = GPIOx_AF_GPIO;

    LHL_GPIO_Init(TEMPLATE_LED_PORT, &GPIO_InitStructure);
}

/* 配置UART0：P0.1为RX，P0.2为TX，波特率115200-8N1 */
void UART0_Config(void)
{
    GPIO_InitTypeDef GPIO_InitStructure;
    UART_InitTypeDef UART_InitStructure;

    GPIO_InitStructure.Pin            = TEMPLATE_UART_RX_PIN;
    GPIO_InitStructure.Mode           = GPIO_MODE_INPUT;
    GPIO_InitStructure.Current        = GPIO_CURRENT_4mA;
    GPIO_InitStructure.Pull           = GPIO_NOPULL;
    GPIO_InitStructure.SchmittTrigger = ENABLE;
    GPIO_InitStructure.Alternate      = GPIO0_1_AF_SIN0;
    LHL_GPIO_Init(TEMPLATE_UART_PORT, &GPIO_InitStructure);

    GPIO_InitStructure.Pin            = TEMPLATE_UART_TX_PIN;
    GPIO_InitStructure.Mode           = GPIO_MODE_OUTPUT_PP;
    GPIO_InitStructure.Current        = GPIO_CURRENT_4mA;
    GPIO_InitStructure.Pull           = GPIO_NOPULL;
    GPIO_InitStructure.SchmittTrigger = DISABLE;
    GPIO_InitStructure.Alternate      = GPIO0_2_AF_SOUT0;
    LHL_GPIO_Init(TEMPLATE_UART_PORT, &GPIO_InitStructure);

    UART_InitStructure.UART_BaudRate   = 115200;
    UART_InitStructure.UART_WordLength = UART_WordLength_8b;
    UART_InitStructure.UART_StopBits   = UART_StopBits_1;
    UART_InitStructure.UART_Parity     = UART_Parity_None;
    if (LHL_UART_Init(pUART0, &UART_InitStructure) != LHL_OK)
    {
        /* 故障诊断：记录故障码并以 100ms 快闪提示（若板级避让 P0.0，须同步更换诊断脚） */
        s_init_fault_code = 1U;
        while(1)
        {
            LHL_GPIO_TogglePin(TEMPLATE_LED_PORT, TEMPLATE_LED_PIN);
            LHL_Delay_uS(100000UL);
        }
    }
}

/*********************************End of File**********************************/
