/******************************************************************************
 * 模板：main_signal_chain.c —— 变送器主信号链骨架
 * ADC0 单路差分采集（未验证）→ UART0 打印 → DAC 环路输出
 * （验证边界：电压模式仅官方例程/源码复核；电流模式 4mA 恒流点与 HART 发送测试码已上板，
 *  其余电流点及 HART 接收/协议帧未验证；ADC 仅单端一档曾上板，差分与双路均未验证）
 ******************************************************************************
 * 抽取出处（逐段对应，可回源核对）：
 *   - 整体结构与 SystemClock_Config（4MHz 变体）：
 *     LH32M0G314-PWM-P05/Example/LH32M0G3x/PWM_P05/main.c
 *   - GPIO_Config、UART0_Config：
 *     LH32M0G-DAC-VOUT/Example/LH32M0G3x/Template_Minimal/main.c
 *   - DAC_Config_VoltageMode 字段口径：DAC_VOUT/main.c（按纪律补返回值检查）
 *   - ADC_Config / ADC_ReadVoltage：出自工程 lh32m0g3x_adc.h/.c 实读（差分路径未上板验证）
 *   - DAC_Config_CurrentMode / Loop_SetCurrent_mA：出自 RM PreB §13.3.2
 *     （4mA 点与发送测试码已上板，其余量程点未验证）
 * 使用：先落引脚分配表再改 @@ @@；ADC 通道与 Reference（单位：V）按板级实填。
 * 编码：UTF-8 无 BOM（LF）。
 ******************************************************************************/

/* === LH32 MANIFEST ===
module: main_signal_chain
track: lhl-api
mcu: LH32M0G314
manual: RM PreB §17.3.1, §4, §20, §12, §13.3.1, §13.3.2
pins: P0.0 (LED, GPIO_OUT), P0.1 (UART0_RX, AF_SIN0), P0.2 (UART0_TX, AF_SOUT0), AIN0 (ADC0_AINP, ANALOG), AIN1 (ADC0_AINM, ANALOG), DAC_OUT (VDAC, QFN40 pin17, ANALOG), FILTER (HART_FLT, QFN40 pin24, ANALOG), FB (CURRENT_FB, QFN40 pin23, ANALOG), LOOPN (Loop-, ANALOG)
vectors: (none)
clocks: RCC_SYSCLK_SRC_HSI_DIV2, RCC_SYSCLK_DIV4, RCC_APB2ENR_AFEEN/ADC0EN (库内开启), RCC_APB1ENR_DACEN (库内开启)
regdirect: (none)
depends: lh32m0g3x_iwdg.c, lh32m0g3x_rcc.c, lh32m0g3x_gpio.c, lh32m0g3x_uart.c, lh32m0g3x_adc.c, lh32m0g3x_dac.c, lh32m0g3x_lhl.c
=== END MANIFEST === */
/* 注：QFN40 pin24 与 AIN10 复用（启用滤波/HART 时禁作 ADC/IEXC）；pin23 与 AIN9 复用（切换电压模式时移除 LOOPN，FB 短接 DAC_OUT 且 AIN9 禁作 ADC 输入） */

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
#define APP_LOOP_PERIOD_US            100000UL    /* 主循环节拍 100ms（占位，按采样率改） */
#define ADC_POLL_TIMEOUT              100000U     /*@@ ADC 等待超时计数，按 FS 数据率核算 @@*/

/* Private declaration -------------------------------------------------------*/
void SystemClock_Config(void);
void GPIO_Config(void);
void UART0_Config(void);
void ADC_Config(void);
LHL_StatusTypeDef ADC_ReadVoltage(ADC_ID_t ADCx, ADC_InitTypeDef *init, float *out_volt);
void DAC_Config_VoltageMode(void);
void DAC_Config_CurrentMode(void);
void Loop_SetCurrent_mA(float current_ma);

/* Private variable ----------------------------------------------------------*/
static ADC_InitTypeDef s_adc0_init; /* 换算口径（Reference 字段，单位 V）需在读数时传回 GetVoltage */
static volatile uint32_t s_init_fault_code = 0U; /* 故障码（供调试器查看）：1U = UART0_Init 失败 */

/* Functions -----------------------------------------------------------------*/
int main(void)
{
    float v0 = 0.0f;

    /* 上电后IWDG默认开启，若无处理约20秒后复位（RM §17.3.1） */
    LHL_IWDG_Stop();

    /* 1. 配置系统时钟到4MHz */
    SystemClock_Config();

    /* 2. LED 心跳脚 + UART0（printf 观测口） */
    GPIO_Config();
    UART0_Config();

    /* 3. ADC 采集链 */
    ADC_Config();

    /* 4. DAC 环路输出：变送器默认电流模式。
       若先验电压输出，把本行换成 DAC_Config_VoltageMode()（官方例程/源码复核，无本仓库独立上板记录）。 */
    DAC_Config_CurrentMode();
    Loop_SetCurrent_mA(4.0f); /* 上电默认环路 4mA（零点） */

    printf("\r\nSignal chain booted (ADC0 diff & DAC >4mA UNVERIFIED).\r\n");

    while(1)
    {
        /* 采集 → 判状态 → 打印 → 环路输出（超时故障分支严禁当 0V 继续参与控制） */
        if (ADC_ReadVoltage(ADC_0, &s_adc0_init, &v0) == LHL_OK)
        {
            printf("ADC0 = %.4f V\r\n", (double)v0);

            /*@@ 业务换算：v0 → 目标环路电流（4~20mA），再 Loop_SetCurrent_mA() 输出 @@*/
        }
        else
        {
            printf("ADC0 poll timeout!\r\n");
            /*@@ 超时故障安全处理（例如维持安全电流或置 NAMUR 报警点），严禁静默输出 0V/4mA @@*/
        }

        LHL_GPIO_TogglePin(TEMPLATE_LED_PORT, TEMPLATE_LED_PIN);
        LHL_Delay_uS(APP_LOOP_PERIOD_US);
    }
}

/* 使用内部HSI时钟，将HCLK/APB时钟统一配置到4MHz（出处：PWM_P05 例程，同模板变体 A） */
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

/* 配置UART0：P0.1为RX，P0.2为TX，波特率115200-8N1（出处：Template_Minimal 例程） */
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

/******************************************************************************
 * ADC0 单通道连续差分采集配置（未验证配方；单端 AIN8 对 AVSS 已跑通，见 adc-sigma-delta.md）。
 * 函数/字段/枚举出自 lh32m0g3x_adc.h 实读；通道与基准按板级实填 @@ @@。
 ******************************************************************************/
void ADC_Config(void)
{
    REF_InitTypeDef REF_InitStructure;

    /* 基准：内部 2.5V（按板级基准走法改：如单端接 AVSS 则 ReferenceSelect 用 ADC_REF_REFP_to_AVSS） */
    REF_InitStructure.VREF         = REF_INTERNAL_2P5V;
    REF_InitStructure.VREF_Boost   = DISABLE;
    REF_InitStructure.VDRIVE       = REF_INTERNAL_OFF;
    REF_InitStructure.VDRIVE_Boost = DISABLE;
    if (LHL_REF_Init(&REF_InitStructure) != LHL_OK)
    {
        while(1)
        {
        }
    }

    s_adc0_init.Mode            = ADC_MODE_CONTINUOUS_CONVERSION;
    s_adc0_init.Trigger         = ADC_TRIGGER_SOFTWARE;
    s_adc0_init.AINP            = ADC0_AINP_AIN0;              /*@@ 按引脚表改差分正端 @@*/
    s_adc0_init.AINM            = ADC0_AINM_AIN1;              /*@@ 按引脚表改差分负端（单端选 ADC0_AINM_AVSS） @@*/
    s_adc0_init.PGA             = ADC_PGA_GAIN_1;              /*@@ 按信号幅度选增益/旁路 @@*/
    s_adc0_init.FS              = ADC_SPS_60;                  /*@@ 按数据率与建立时间选（RM §12.3.2.6）@@*/
    s_adc0_init.Code            = ADC_CODE_BIPOLAR;
    s_adc0_init.ReferenceSelect = ADC_REF_REFP_to_REFN;        /*@@ 硬约束 P-09：REFN 未接 AGND 时必须改 ADC_REF_REFP_to_AVSS @@*/
    s_adc0_init.REF_BUFP        = ENABLE;
    s_adc0_init.REF_BUFM        = ENABLE;
    s_adc0_init.REF_Precharge   = DISABLE;
    s_adc0_init.Reserved        = 0U;
    s_adc0_init.Reference       = 2.5f;                        /* 官方换算单位：伏特（V），必须与板级实际基准一致 */

    if (LHL_ADC_Init(ADC_0, &s_adc0_init) != LHL_OK)
    {
        while(1)
        {
        }
    }
    LHL_ADC_Start(ADC_0);

    /* IEXC 激励（如需，未验证）：LHL_ADC_StartExcitationCurrent(EXC_CURRENT_SRC0,
       EXC_CURRENT_100uA, EXC_CURRENT_AIN2); —— 回流必须回 AGND，与 DAC 环路
       回流分开（known-pitfalls.md P-02）；通道仅限 AIN2/3/4/5/7/8/10/11。 */
}

/* 带超时轮询读一次并换算为电压（V）；超时直接返回失败状态，不写 *out_volt */
LHL_StatusTypeDef ADC_ReadVoltage(ADC_ID_t ADCx, ADC_InitTypeDef *init, float *out_volt)
{
    uint32_t raw;
    LHL_StatusTypeDef status;

    if ((init == NULL) || (out_volt == NULL))
    {
        return LHL_ERROR;
    }

    status = LHL_ADC_PollForConversion(ADCx, ADC_POLL_TIMEOUT);
    if (status != LHL_OK)
    {
        return status;
    }

    raw = LHL_ADC_GetData(ADCx);
    *out_volt = LHL_ADC_GetVoltage(raw, init);
    return LHL_OK;
}

/******************************************************************************
 * DAC 电压模式配置（官方例程/源码复核，出处：DAC_VOUT 例程 DAC_Config()，无本仓库独立上板记录）。
 * 注意板级：FB(QFN40 pin23) 必须片外短接到 DAC_OUT(QFN40 pin17) 输出节点，短接后 AIN9 不可用（P-03）；
 * 其它封装脚号以对应 Datasheet 为准；5V 档要求 AVDD>5.02V（P-04）。本模板按纪律补查 LHL_DAC_Init 返回值（例程未查）。
 ******************************************************************************/
void DAC_Config_VoltageMode(void)
{
    DAC_InitTypeDef DAC_InitStructure;

    DAC_InitStructure.Output_Mode        = DAC_OUTPUT;             /* DAC输出 */
    DAC_InitStructure.DAC_Mode           = DAC_VOLTAGE_MODE;       /* DAC电压输出模式 */
    DAC_InitStructure.DAC_Voltage_Range  = DAC_VOLTAGE_RANGE_2P5V; /* 电压量程2.5V */
    DAC_InitStructure.CLoad_Capability   = DAC_CLOAD_0_to_25nF;    /* 最大负载电容25nF */
    DAC_InitStructure.Filter             = DISABLE;                /* 禁用Filter（开启会衰减高频输出信号） */
    DAC_InitStructure.Trigger            = DAC_TRIGGER_SOFTWARE;   /* 软件写DAC_DATA即更新 */
    DAC_InitStructure.LoopN_Div          = DISABLE;                /* 禁用LoopN分压电阻 */
    DAC_InitStructure.PWM_Drive_Strength = DAC_DRV_STR_WEAKEST;    /* PWM数字模式时的驱动强度控制 */

    if (LHL_DAC_Init(&DAC_InitStructure) != LHL_OK)
    {
        while(1)
        {
        }
    }
    LHL_DAC_Start();
}

/******************************************************************************
 * DAC 电流模式（4-20mA 环路）配置，RM PreB §13.3.2 片内通路。
 * 4mA 恒流点与 HART 发送测试码已上板，其余量程点与 HART 接收/协议未验证。
 * 板级必须同时成立（见 references/dac-modes.md 与 P-05；脚号为 QFN40 参考，其它封装以 Datasheet 为准）：
 *   LHE2700 HART_OUT → CHART(1nF) → FILTER(AIN10/FILTER/HART, QFN40 pin24，启用后 AIN10 不可作 ADC/IEXC)；CFILTER(47nF) 对 AGND；
 *   电流阱 = 外置 NPN + 50Ω 采样电阻 + FB(QFN40 pin23) + DAC_OUT(QFN40 pin17) + LOOPN；FILTER_EN 必须为 1。
 ******************************************************************************/
void DAC_Config_CurrentMode(void)
{
    DAC_InitTypeDef DAC_InitStructure;

    DAC_InitStructure.Output_Mode        = DAC_OUTPUT;
    DAC_InitStructure.DAC_Mode           = DAC_CURRENT_MODE;       /* 电流输出模式（§13.3.2） */
    DAC_InitStructure.DAC_Voltage_Range  = DAC_VOLTAGE_RANGE_2P5V; /* 电流模式下按头文件口径填，全字段显式赋值 */
    DAC_InitStructure.CLoad_Capability   = DAC_CLOAD_0_to_100pF;   /* 同上 */
    DAC_InitStructure.Filter             = ENABLE;                 /* FILTER_EN=1，HART 通路必需（§13.3.2） */
    DAC_InitStructure.Trigger            = DAC_TRIGGER_SOFTWARE;
    DAC_InitStructure.LoopN_Div          = DISABLE;                /*@@ 按 §13.3.2/§13.3.5 与板级分压设计定 @@*/
    DAC_InitStructure.PWM_Drive_Strength = DAC_DRV_STR_WEAKEST;

    if (LHL_DAC_Init(&DAC_InitStructure) != LHL_OK)
    {
        while(1)
        {
        }
    }
    LHL_DAC_Start();
}

/* 按 ILOOP = DAC_DATA/2^16 × 24mA（§13.3.2）设定环路电流 */
void Loop_SetCurrent_mA(float current_ma)
{
    uint32_t code;

    if (current_ma < 0.0f)
    {
        current_ma = 0.0f;
    }
    if (current_ma > 24.0f)
    {
        current_ma = 24.0f;
    }
    code = (uint32_t)(current_ma * 65536.0f / 24.0f + 0.5f);
    if (code > 0xFFFFU)
    {
        code = 0xFFFFU;
    }
    LHL_DAC_SetData((uint16_t)code);
}

/*********************************End of File**********************************/
