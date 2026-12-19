/* 纯电流模式：量程位不决定环路电流，填 5V 档只是防栈垃圾，L7 不得命中 */
void cfg(void) { s.DAC_Mode = DAC_CURRENT_MODE; s.Filter = ENABLE; s.DAC_Voltage_Range = DAC_VOLTAGE_RANGE_5V; }
