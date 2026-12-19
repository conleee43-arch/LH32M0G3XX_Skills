/* 电压模式语境下填 5V 绝对档，L7 须命中（同时命中 L3，属预期） */
void cfg(void) { s.DAC_Mode = DAC_VOLTAGE_MODE; s.DAC_Voltage_Range = DAC_VOLTAGE_RANGE_5V; }
