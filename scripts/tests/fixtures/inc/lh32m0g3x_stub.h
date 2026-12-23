/* 单测夹具：模拟工程 inc 头文件（声明名单来源） */
#ifndef LH32M0G3X_STUB_H
#define LH32M0G3X_STUB_H
typedef enum { LHL_OK = 0, LHL_ERROR = 1 } LHL_StatusTypeDef;
LHL_StatusTypeDef LHL_Real_Init(void *cfg);
void LHL_Real_Run(void);
void LHL_IWDG_Stop(void);
void LHL_Unimpl_Flush(void); /* 声明未实现，lib 里故意不给定义 */
#endif
