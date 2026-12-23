/* 单测夹具：模拟工程 lib 实现（LHL_Unimpl_Flush 故意缺席） */
#include "lh32m0g3x_stub.h"
LHL_StatusTypeDef LHL_Real_Init(void *cfg) { (void)cfg; return LHL_OK; }
void LHL_Real_Run(void) { }
void LHL_IWDG_Stop(void) { }
