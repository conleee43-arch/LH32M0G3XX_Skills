/* 无 DAC_VOLTAGE_MODE 字面量，但经 LHL_DAC_SetRange 设量程，L7 须命中 */
void cfg(void) { LHL_DAC_SetRange(DAC_VOLTAGE_RANGE_5V); }
